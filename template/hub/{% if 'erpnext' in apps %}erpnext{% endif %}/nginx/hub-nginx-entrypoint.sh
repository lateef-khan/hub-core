#!/bin/bash
set -euo pipefail

root="${HUB_NGINX_ROOT:-}"
stock_template=/templates/nginx/frappe.conf.template
agno_url="${HUB_AGNO_URL:-}"

fail() { echo "hub-nginx-entrypoint.sh: $*" >&2; exit 1; }

cp "$root/templates/nginx/security_headers.conf" "$root/etc/nginx/snippets/security_headers.conf"

work="$(mktemp -d)"

# shellcheck disable=SC2016
origin='proxy_set_header Origin $proxy_x_forwarded_proto://$host;'
# shellcheck disable=SC2016
api_ext='rewrite ^/api/ext/([a-z0-9_]+)/(v[0-9]+)/([a-z0-9_]+)$ /api/method/$1.$2.$3 last;'
rules="$api_ext"

if [ -n "$agno_url" ]; then
    [[ "$agno_url" =~ ^http://[a-z0-9.-]+:[0-9]+$ ]] || fail "HUB_AGNO_URL is not http://<host>:<port>: $agno_url"
    # shellcheck disable=SC2016
    ask_ai='location ~ ^/ask-ai/([A-Za-z0-9_-]+)$ { limit_except POST { deny all; } resolver 127.0.0.11 valid=10s ipv6=off; set $hub_agno '"$agno_url"'; proxy_pass $hub_agno/ask/$1/agui; proxy_http_version 1.1; proxy_set_header Connection ""; proxy_set_header Cookie ""; proxy_set_header X-Forwarded-For $remote_addr; proxy_buffering off; proxy_cache off; proxy_read_timeout ${PROXY_READ_TIMEOUT}; }'
    rules="$rules
	$ask_ai"
fi

sed "/location \/socket\.io {/,/proxy_pass/ s|proxy_set_header Origin .*;|$origin|" "$root$stock_template" \
    | RULES="$rules" awk '/^[[:space:]]*location \/socket\.io \{/ { print "\t" ENVIRON["RULES"] "\n" } { print }' \
    >"$work/frappe.conf.template"

sed -n '/location \/socket\.io {/,/proxy_pass/p' "$work/frappe.conf.template" | grep -qF "$origin" \
    || fail "the /socket.io block of $stock_template has no Origin line to change"
grep -qxF "	$api_ext" "$work/frappe.conf.template" || fail "$stock_template has no /socket.io block to put the /api/ext rule before"

stock_entrypoint="$(command -v nginx-entrypoint.sh)"
sed "s|<$stock_template|<$work/frappe.conf.template|" "$stock_entrypoint" >"$work/nginx-entrypoint.sh"
grep -qF "<$work/frappe.conf.template" "$work/nginx-entrypoint.sh" || fail "$stock_entrypoint does not read <$stock_template"

exec bash "$work/nginx-entrypoint.sh"

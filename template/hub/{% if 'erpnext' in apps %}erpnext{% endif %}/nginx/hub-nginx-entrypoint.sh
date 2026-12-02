#!/bin/bash
# Writes nginx's security headers, makes the realtime proxy's Origin match the visitor's Host, adds the /api/ext
# addresses, then runs frappe_docker's nginx-entrypoint.sh. Only the ERP itself may frame the ERP.
#
# The framework's realtime server drops a browser whose Host and Origin host names differ ("Invalid origin"), and then
# nothing new, such as a comment, shows on an open page until it is refreshed. frappe_docker's template sends
# Host $host (the address the visitor typed) and builds Origin from FRAPPE_SITE_NAME_HEADER. Its default for that
# is $host, which agrees, but only because it assumes a site named after its domain (frappe_docker's env docs:
# set it "when accessing by IP or need explicit site name"). Hub Core names the site `erp`, so Origin was `erp`
# and never agreed. A site named differently from its domain hits this in any frappe_docker setup
# (https://discuss.frappe.io/t/sitename-different-than-hostname-in-docker-setup/61233).
#
# The fix is the Origin line alone: it becomes the visitor's own $host. Host and X-Frappe-Site-Name stay stock.
# X-Frappe-Site-Name is FRAPPE_SITE_NAME_HEADER, which may be a nginx variable such as a `map $host $frappe_site`,
# so one frontend can serve many sites and each socket joins its own.
#
# The realtime server then asks the framework who the user is. The framework version 16.54 (frappe/frappe#40312) does that at
# webserver_host:webserver_port from common_site_config.json, with the X-Frappe-Site-Name of the socket, and not at
# the Origin address. The ops kit's configurator sets them to backend:8000, which is gunicorn, so the call stays
# inside Docker and reaches the right site however the visitor's address resolves, even a name behind a login
# page or one with no route out of Docker. The framework version 16.52 and older do not read them, which is why Hub Core pins 16.54.
#
# /api/ext/<name>/v<N>/<job> is an internal rewrite to /api/method/<name>.v<N>.<job>, so a company's partner API has
# an address without /api/method/ (docs/erp-app/partner-api.md). Each part is lowercase letters, digits and `_`, and
# the middle one must be v and a number, so the rule reaches only a versioned alias and never one of the framework's own
# methods. Anything else under /api/ext is passed on unchanged, and the framework answers 404.
#
# This runs as frappe, who cannot change the root-owned /templates, so it changes a copy of the template and
# runs a copy of the stock entrypoint that reads it. HUB_NGINX_ROOT (empty in the image) is for the ops kit's test.
set -euo pipefail

root="${HUB_NGINX_ROOT:-}"
stock_template=/templates/nginx/frappe.conf.template

fail() { echo "hub-nginx-entrypoint.sh: $*" >&2; exit 1; }

cp "$root/templates/nginx/security_headers.conf" "$root/etc/nginx/snippets/security_headers.conf"

work="$(mktemp -d)"

# The single quotes are on purpose: nginx reads $proxy_x_forwarded_proto and $host, not this shell.
# shellcheck disable=SC2016
origin='proxy_set_header Origin $proxy_x_forwarded_proto://$host;'
# shellcheck disable=SC2016
api_ext='rewrite ^/api/ext/([a-z0-9_]+)/(v[0-9]+)/([a-z0-9_]+)$ /api/method/$1.$2.$3 last;'
# The rewrite goes in the server block, above /socket.io: nginx runs it there before it picks a location.
sed "/location \/socket\.io {/,/proxy_pass/ s|proxy_set_header Origin .*;|$origin|" "$root$stock_template" \
    | awk -v rule="$api_ext" '/^[[:space:]]*location \/socket\.io \{/ { print "\t" rule "\n" } { print }' \
    >"$work/frappe.conf.template"

# A new frappe_docker may word this line differently: refuse to start then, so nobody runs the old behaviour.
sed -n '/location \/socket\.io {/,/proxy_pass/p' "$work/frappe.conf.template" | grep -qF "$origin" \
    || fail "the /socket.io block of $stock_template has no Origin line to change"
grep -qxF "	$api_ext" "$work/frappe.conf.template" || fail "$stock_template has no /socket.io block to put the /api/ext rule before"

stock_entrypoint="$(command -v nginx-entrypoint.sh)"
sed "s|<$stock_template|<$work/frappe.conf.template|" "$stock_entrypoint" >"$work/nginx-entrypoint.sh"
grep -qF "<$work/frappe.conf.template" "$work/nginx-entrypoint.sh" || fail "$stock_entrypoint does not read <$stock_template"

exec bash "$work/nginx-entrypoint.sh"

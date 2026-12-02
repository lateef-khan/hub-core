#!/usr/bin/env bash
# Runs hub/erpnext/nginx/hub-nginx-entrypoint.sh on frappe_docker's /socket.io block (copied from its
# frappe.conf.template) and a stand-in for its nginx-entrypoint.sh that fills in the template the same way.
# The framework's realtime server (apps/frappe/realtime/middlewares/authenticate.js) accepts a browser only when the
# host name of the Host header equals the host name of the Origin header, so in the filled-in file those two
# must agree. X-Frappe-Site-Name must stay what FRAPPE_SITE_NAME_HEADER says, a site name or a nginx variable
# such as a host map's, so that one frontend serves many sites and each socket joins its own.
#
#   tests/ops-kit/socketio-origin-test.sh
set -euo pipefail

repo="$(cd "$(dirname "$0")/../.." && pwd)"
entrypoint="$(printf '%s\n' "$repo"/template/hub/*erpnext*/nginx/hub-nginx-entrypoint.sh)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

root="$work/root"
mkdir -p "$root/templates/nginx" "$root/etc/nginx/snippets" "$work/bin"
echo 'add_header X-Test hub;' >"$root/templates/nginx/security_headers.conf"

# shellcheck disable=SC2016
cat >"$root/templates/nginx/frappe.conf.template" <<'TEMPLATE'
	location /socket.io {
		proxy_http_version 1.1;
		proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
		proxy_set_header X-Forwarded-Proto $proxy_x_forwarded_proto;
		proxy_set_header Upgrade $http_upgrade;
		proxy_set_header Connection "upgrade";
		proxy_set_header X-Frappe-Site-Name ${FRAPPE_SITE_NAME_HEADER};
		proxy_set_header Origin $proxy_x_forwarded_proto://${FRAPPE_SITE_NAME_HEADER};
		proxy_set_header Host $host;

		proxy_pass http://socketio-server;
	}

	location / {
		proxy_set_header X-Frappe-Site-Name ${FRAPPE_SITE_NAME_HEADER};
		proxy_set_header Host $host;
		proxy_pass http://frappe-server;
	}
TEMPLATE

# The stock entrypoint's last steps, with its fixed template path, writing where the test can read it.
# shellcheck disable=SC2016
cat >"$work/bin/nginx-entrypoint.sh" <<'STOCK'
#!/bin/bash
set -e
envsubst '${NGINX_LISTEN_PORT}
  ${FRAPPE_SITE_NAME_HEADER}' \
  </templates/nginx/frappe.conf.template >"$FRAPPE_CONF"
STOCK
chmod +x "$work/bin/nginx-entrypoint.sh"

# $1 is FRAPPE_SITE_NAME_HEADER: a fixed site name, or a nginx variable such as a host map's.
run() {
    HUB_NGINX_ROOT="$root" TMPDIR="$work" PATH="$work/bin:$PATH" FRAPPE_CONF="$work/frappe.conf" \
        FRAPPE_SITE_NAME_HEADER="$1" NGINX_LISTEN_PORT=8080 "$entrypoint"
}

header() { sed -n "s/^[[:space:]]*proxy_set_header $1 \(.*\);\$/\1/p" <<<"$2"; }

# One site named `erp`, as Hub Core sets it, and a company whose host map picks the site from the visitor's host.
# shellcheck disable=SC2016
for site_header in erp '$frappe_site'; do
    rm -f "$work/frappe.conf"
    run "$site_header"

    cmp -s "$root/templates/nginx/security_headers.conf" "$root/etc/nginx/snippets/security_headers.conf" \
        || fail "the security headers were not written"

    socket="$(sed -n '/location \/socket\.io {/,/proxy_pass/p' "$work/frappe.conf")"
    origin="$(header Origin "$socket")"
    host="$(header Host "$socket")"
    origin_host="${origin#*://}"
    [ -n "$host" ] || fail "/socket.io sends no Host"
    # The visitor's own host name in both: the same nginx variable, whatever the site is called.
    [ "$host" = '$host' ] || fail "/socket.io Host is '$host', not the visitor's"
    [ "${origin_host%%:*}" = '$host' ] || fail "Origin '$origin' and Host '$host' have different host names"
    [ "$(header X-Frappe-Site-Name "$socket")" = "$site_header" ] \
        || fail "X-Frappe-Site-Name in /socket.io is not '$site_header'"

    # Only the Origin line changes: the rest of the site still sends the visitor's Host and the stock site name.
    rest="$(sed -n '/location \/ {/,$p' "$work/frappe.conf")"
    [ "$(header Host "$rest")" = '$host' ] || fail "location / no longer sends the visitor's Host"
    [ "$(header X-Frappe-Site-Name "$rest")" = "$site_header" ] || fail "location / no longer sends '$site_header' as the site"

    echo "ok: FRAPPE_SITE_NAME_HEADER=$site_header: /socket.io sends Origin $origin, Host $host and that site name"
done

# A frappe_docker whose block has no Origin line to change must stop the frontend.
printf 'location /socket.io {\n\tproxy_pass http://socketio-server;\n}\n' >"$root/templates/nginx/frappe.conf.template"
rm -f "$work/frappe.conf"
if run erp 2>/dev/null; then
    fail "the entrypoint started on a template without the Origin line"
fi
[ ! -e "$work/frappe.conf" ] || fail "the entrypoint ran the stock entrypoint on a template it could not change"
echo "ok: a template it cannot change stops the frontend"

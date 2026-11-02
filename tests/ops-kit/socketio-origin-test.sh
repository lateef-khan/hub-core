#!/usr/bin/env bash
# Runs hub/erpnext/nginx/hub-nginx-entrypoint.sh on frappe_docker's /socket.io block (copied from its
# frappe.conf.template) and a stand-in for its nginx-entrypoint.sh that fills in the template the same way.
# Frappe's realtime server (apps/frappe/realtime/middlewares/authenticate.js) accepts a browser only when the
# host name of the Host header equals the host name of the Origin header, so in the filled-in file those two
# must agree, and X-Frappe-Site-Name must still be the site name.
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

run() {
    HUB_NGINX_ROOT="$root" TMPDIR="$work" PATH="$work/bin:$PATH" FRAPPE_CONF="$work/frappe.conf" \
        FRAPPE_SITE_NAME_HEADER=erp NGINX_LISTEN_PORT=8080 "$entrypoint"
}

run

cmp -s "$root/templates/nginx/security_headers.conf" "$root/etc/nginx/snippets/security_headers.conf" \
    || fail "the security headers were not written"

socket="$(sed -n '/location \/socket\.io {/,/proxy_pass/p' "$work/frappe.conf")"
header() { sed -n "s/^[[:space:]]*proxy_set_header $1 \(.*\);\$/\1/p" <<<"$2"; }

origin="$(header Origin "$socket")"
host="$(header Host "$socket")"
origin_host="${origin#*://}"
[ -n "$host" ] || fail "/socket.io sends no Host"
[ "${origin_host%%:*}" = "${host%%:*}" ] || fail "Origin '$origin' and Host '$host' have different host names"
[ "$(header X-Frappe-Site-Name "$socket")" = "erp" ] || fail "X-Frappe-Site-Name in /socket.io is not the site name"

# Only /socket.io changes: the rest of the site still sends the visitor's Host.
rest="$(sed -n '/location \/ {/,$p' "$work/frappe.conf")"
# shellcheck disable=SC2016
[ "$(header Host "$rest")" = '$host' ] || fail "location / no longer sends the visitor's Host"

echo "ok: /socket.io sends Origin $origin and Host $host, site name erp"

# A frappe_docker whose block has no Origin or Host line to change must stop the frontend.
printf 'location /socket.io {\n\tproxy_pass http://socketio-server;\n}\n' >"$root/templates/nginx/frappe.conf.template"
rm -f "$work/frappe.conf"
if run 2>/dev/null; then
    fail "the entrypoint started on a template without the Origin and Host lines"
fi
[ ! -e "$work/frappe.conf" ] || fail "the entrypoint ran the stock entrypoint on a template it could not change"
echo "ok: a template it cannot change stops the frontend"

#!/usr/bin/env bash
# Checks hub/erpnext/nginx/hub-socketio-origin.sh on frappe_docker's /socket.io block (copied from its
# frappe.conf.template). Frappe's realtime server (apps/frappe/realtime/middlewares/authenticate.js) accepts a
# browser only when the host name of the Host header equals the host name of the Origin header, so after the
# script and nginx's envsubst those two must agree, and X-Frappe-Site-Name must still be the site name.
#
#   tests/ops-kit/socketio-origin-test.sh
set -euo pipefail

repo="$(cd "$(dirname "$0")/../.." && pwd)"
script="$(printf '%s\n' "$repo"/template/hub/*erpnext*/nginx/hub-socketio-origin.sh)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

# shellcheck disable=SC2016
cat >"$work/frappe.conf.template" <<'TEMPLATE'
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

"$script" "$work/frappe.conf.template"

# shellcheck disable=SC2016
# The filled-in file, as nginx-entrypoint.sh makes it with the frontend's settings in compose.yaml.
FRAPPE_SITE_NAME_HEADER=erp NGINX_LISTEN_PORT=8080 \
    envsubst '${FRAPPE_SITE_NAME_HEADER} ${NGINX_LISTEN_PORT}' <"$work/frappe.conf.template" >"$work/frappe.conf"

socket="$(sed -n '/location \/socket\.io {/,/proxy_pass/p' "$work/frappe.conf")"
header() { sed -n "s/^[[:space:]]*proxy_set_header $1 \(.*\);\$/\1/p" <<<"$2"; }

origin="$(header Origin "$socket")"
host="$(header Host "$socket")"
origin_host="${origin#*://}"
[ "${origin_host%%:*}" = "${host%%:*}" ] || fail "Origin '$origin' and Host '$host' have different host names"
[ "$(header X-Frappe-Site-Name "$socket")" = "erp" ] || fail "X-Frappe-Site-Name in /socket.io is not the site name"

# Only /socket.io changes: the rest of the site still sends the visitor's Host.
rest="$(sed -n '/location \/ {/,$p' "$work/frappe.conf")"
# shellcheck disable=SC2016
[ "$(header Host "$rest")" = '$host' ] || fail "location / no longer sends the visitor's Host"

echo "ok: /socket.io sends Origin $origin and Host $host, site name erp"

# A frappe_docker whose block has no Origin or Host line to change must fail the image build.
printf 'location /socket.io {\n\tproxy_pass http://socketio-server;\n}\n' >"$work/other.template"
if "$script" "$work/other.template" 2>/dev/null; then
    fail "the script passed on a template without the Origin and Host lines"
fi
echo "ok: a template it cannot change fails"

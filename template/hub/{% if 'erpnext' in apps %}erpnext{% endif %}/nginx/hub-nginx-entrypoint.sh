#!/bin/bash
# Writes nginx's security headers, makes the realtime proxy's Host and Origin agree, then runs frappe_docker's
# nginx-entrypoint.sh. Only ERPNext itself may frame ERPNext.
#
# Frappe's realtime server drops a browser whose Host and Origin host names differ ("Invalid origin"), and then
# nothing new, such as a comment, shows on an open page until it is refreshed. frappe_docker's template builds
# Origin from FRAPPE_SITE_NAME_HEADER, which Hub Core sets to the site name `erp`, while Host is the address
# the visitor typed. They never agree.
#
# The realtime server also calls the Origin address to find out who the user is, so it must be an address that
# server can reach. A public name can fail from inside Docker (a tunnel, no route out, `127.0.0.1` on a test
# site), so both headers use the frontend's own name on the Docker network. X-Frappe-Site-Name stays the site name.
#
# This runs as frappe, who cannot change the root-owned /templates, so it changes a copy of the template and
# runs a copy of the stock entrypoint that reads it. HUB_NGINX_ROOT (empty in the image) is for the ops kit's test.
set -euo pipefail

root="${HUB_NGINX_ROOT:-}"
stock_template=/templates/nginx/frappe.conf.template

fail() { echo "hub-nginx-entrypoint.sh: $*" >&2; exit 1; }

cp "$root/templates/nginx/security_headers.conf" "$root/etc/nginx/snippets/security_headers.conf"

work="$(mktemp -d)"

# The single quotes are on purpose: nginx-entrypoint.sh fills in ${NGINX_LISTEN_PORT}.
# shellcheck disable=SC2016
sed '/location \/socket\.io {/,/proxy_pass/ {
    s|proxy_set_header Origin .*;|proxy_set_header Origin http://frontend:${NGINX_LISTEN_PORT};|
    s|proxy_set_header Host .*;|proxy_set_header Host frontend:${NGINX_LISTEN_PORT};|
}' "$root$stock_template" >"$work/frappe.conf.template"

# A new frappe_docker may word these lines differently: refuse to start then, so nobody runs the old behaviour.
# shellcheck disable=SC2016
for line in 'proxy_set_header Origin http://frontend:${NGINX_LISTEN_PORT};' 'proxy_set_header Host frontend:${NGINX_LISTEN_PORT};'; do
    grep -qF "$line" "$work/frappe.conf.template" || fail "the /socket.io block of $stock_template has no '$line'"
done

stock_entrypoint="$(command -v nginx-entrypoint.sh)"
sed "s|<$stock_template|<$work/frappe.conf.template|" "$stock_entrypoint" >"$work/nginx-entrypoint.sh"
grep -qF "<$work/frappe.conf.template" "$work/nginx-entrypoint.sh" || fail "$stock_entrypoint does not read <$stock_template"

exec bash "$work/nginx-entrypoint.sh"

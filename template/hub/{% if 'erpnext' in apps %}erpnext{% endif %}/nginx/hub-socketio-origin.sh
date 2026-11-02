#!/bin/sh
# Image build step: makes the frontend's /socket.io proxy send Host and Origin that agree.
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
#   hub-socketio-origin.sh [template]
set -eu

template="${1:-/templates/nginx/frappe.conf.template}"

# The single quotes are on purpose: nginx-entrypoint.sh fills in ${NGINX_LISTEN_PORT} when the frontend starts.
# shellcheck disable=SC2016
sed -i '/location \/socket\.io {/,/proxy_pass/ {
    s|proxy_set_header Origin .*;|proxy_set_header Origin http://frontend:${NGINX_LISTEN_PORT};|
    s|proxy_set_header Host .*;|proxy_set_header Host frontend:${NGINX_LISTEN_PORT};|
}' "$template"

# A new frappe_docker may word these lines differently: fail the build then, so nobody ships the old behaviour.
# shellcheck disable=SC2016
for line in 'proxy_set_header Origin http://frontend:${NGINX_LISTEN_PORT};' 'proxy_set_header Host frontend:${NGINX_LISTEN_PORT};'; do
    grep -qF "$line" "$template" || { echo "hub-socketio-origin.sh: the /socket.io block of $template has no '$line'" >&2; exit 1; }
done

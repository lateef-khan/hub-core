#!/bin/bash
# Writes nginx's security headers, then starts frappe_docker's nginx. Only ERPNext itself may frame ERPNext.
set -euo pipefail

cp /templates/nginx/security_headers.conf /etc/nginx/snippets/security_headers.conf

exec nginx-entrypoint.sh

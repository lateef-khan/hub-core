#!/usr/bin/env bash
# Prints `--profile mail` when the Microsoft 365 mail server is on, which is when .secrets.env
# (written by env.sh, from OPENWEBUI_MAIL_* in secrets/<env>.env) has MAIL_ENABLED=true and all four of
# MAIL_TENANT_ID, MAIL_CLIENT_ID, MAIL_CLIENT_SECRET and MAIL_API_KEY. Prints nothing otherwise, and then
# compose leaves the ms365-mail service out of every command. The justfile calls it after env.sh has
# written the file, with the app's folder as the current folder.
#
#   hub/open-webui/mail-profile.sh            --profile mail, or nothing
#   hub/open-webui/mail-profile.sh --missing  while the switch is on, the secrets-file key of each
#                                             of the four that is empty, one per line
set -euo pipefail

file=.secrets.env
[ -f "$file" ] || exit 0

value() {
    grep -m1 "^$1=" "$file" | cut -d= -f2- || true
}

[ "$(value MAIL_ENABLED)" = true ] || exit 0

missing=()
for name in MAIL_TENANT_ID MAIL_CLIENT_ID MAIL_CLIENT_SECRET MAIL_API_KEY; do
    if [ -z "$(value "$name")" ]; then
        missing+=("OPENWEBUI_$name")
    fi
done

if [ "${1:-}" = --missing ]; then
    if [ "${#missing[@]}" -gt 0 ]; then
        printf '%s\n' "${missing[@]}"
    fi
elif [ "${#missing[@]}" -eq 0 ]; then
    echo --profile mail
fi

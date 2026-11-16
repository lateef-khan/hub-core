#!/usr/bin/env bash
# Prints `--profile ms365-mail` when the Microsoft 365 mail server is on, which is when .secrets.env
# (written by env.sh, from OPENWEBUI_MS365_MAIL_* in secrets/<env>.env) has MS365_MAIL_ENABLED=true and all four of
# MS365_MAIL_TENANT_ID, MS365_MAIL_CLIENT_ID, MS365_MAIL_CLIENT_SECRET and MS365_MAIL_API_KEY. Prints nothing otherwise, and then
# compose leaves the ms365-mail service out of every command. The justfile calls it after env.sh has
# written the file, with the app's folder as the current folder.
#
#   hub/open-webui/ms365-mail-profile.sh            --profile ms365-mail, or nothing
#   hub/open-webui/ms365-mail-profile.sh --missing  while the switch is on, the secrets-file key of each
#                                                   of the four that is empty, one per line
set -euo pipefail

file=.secrets.env
[ -f "$file" ] || exit 0

value() {
    grep -m1 "^$1=" "$file" | cut -d= -f2- || true
}

[ "$(value MS365_MAIL_ENABLED)" = true ] || exit 0

missing=()
for name in MS365_MAIL_TENANT_ID MS365_MAIL_CLIENT_ID MS365_MAIL_CLIENT_SECRET MS365_MAIL_API_KEY; do
    if [ -z "$(value "$name")" ]; then
        missing+=("OPENWEBUI_$name")
    fi
done

if [ "${1:-}" = --missing ]; then
    if [ "${#missing[@]}" -gt 0 ]; then
        printf '%s\n' "${missing[@]}"
    fi
elif [ "${#missing[@]}" -eq 0 ]; then
    echo --profile ms365-mail
fi

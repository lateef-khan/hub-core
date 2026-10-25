#!/usr/bin/env bash
# Writes the open-webui app's .secrets.env from secrets/<env>.env. Compose reads it for every
# command. It holds:
#   - the app's own keys, OPENWEBUI_ taken off (OPENWEBUI_GLUE_TOKEN becomes GLUE_TOKEN);
#   - the keys of other apps that the programs read under their shared names (CHATWOOT_URL from
#     Chatwoot__BaseUrl, and so on), and the shared keys that are the same in both files;
#   - every other key that the company's agents.yaml names, for the headers of its MCP servers.
# Empty values are left out, so an unset secret stays unset in the container.
#
#   hub/open-webui/env.sh <dev|prod> <output file> <agents.yaml>
set -euo pipefail

env="${1:?usage: env.sh <dev|prod> <output file> <agents.yaml>}"
out="${2:?usage: env.sh <dev|prod> <output file> <agents.yaml>}"
agents="${3:?usage: env.sh <dev|prod> <output file> <agents.yaml>}"
here="$(cd "$(dirname "$0")" && pwd)"
file="$here/../../secrets/$env.env"

"$here/../secrets/export.sh" "$env" OPENWEBUI_ "$out"

# The secrets file is not sourced: its values are not shell-quoted.
read_secret() {
    grep -m1 "^$1=" "$file" | cut -d= -f2- || true
}
# share <name the programs read> <key in the secrets file>
share() {
    local value
    value="$(read_secret "$2")"
    if [ -n "$value" ]; then
        printf '%s=%s\n' "$1" "$value" >> "$out"
    fi
}

share CHATWOOT_URL Chatwoot__BaseUrl
share CHATWOOT_ACCOUNT_ID Chatwoot__AccountId
share CHATWOOT_ADMIN_TOKEN Chatwoot__Admin__ApiAccessToken
share CHATWOOT_BOT_TOKEN Chatwoot__Bot__ApiAccessToken
share CHATWOOT_PLATFORM_TOKEN Chatwoot__Platform__PlatformToken
share DESK_INBOX_ID Desk__InboxId
share DESK_PHONE_INBOX_ID Desk__PhoneInboxId
share DESK_WEBSITE_INBOX_ID Desk__WebsiteInboxId
share ERP_URL ERPNEXT_HOST_NAME
share ERP_API_KEY Auth__Erp__ApiKey
share ERP_API_SECRET Auth__Erp__ApiSecret
for key in OPENAI_API_KEY QDRANT_API_KEY GOTO_CLIENT_ID GOTO_CLIENT_SECRET GOTO_PERSONAL_ACCESS_TOKEN GOTO_ACCOUNT_KEY; do
    share "$key" "$key"
done

# Compose warns about a variable that is not set at all, and a blank one is fine.
if ! grep -q '^OTEL_ENDPOINT=' "$out"; then
    echo 'OTEL_ENDPOINT=' >> "$out"
fi

# A key that agents.yaml names as the value of a header, such as a tunnel access key.
if [ -f "$agents" ]; then
    { grep -E '^[A-Za-z_][A-Za-z0-9_]*=.+' "$file" || true; } | while IFS= read -r line; do
        key="${line%%=*}"
        if grep -qw -- "$key" "$agents" && ! grep -q "^$key=" "$out"; then
            printf '%s\n' "$line" >> "$out"
        fi
    done
fi

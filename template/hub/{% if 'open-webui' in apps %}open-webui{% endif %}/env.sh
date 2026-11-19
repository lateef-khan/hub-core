#!/usr/bin/env bash
# Writes the open-webui app's .secrets.env from secrets/<env>.env. Compose reads it for every
# command. It holds:
#   - the app's own keys, OPENWEBUI_ taken off (OPENWEBUI_HUB_TOKEN becomes HUB_TOKEN);
#   - the keys of other apps that the programs read under their shared names (CHATWOOT_URL,
#     CHATWOOT_BOT_TOKEN, and so on), which are the same in both files;
#   - the programs' settings that have no default, under the names the programs read
#     (OPENWEBUI_HUB_TOKEN), which compose passes as they are (hub/open-webui/compose.yaml);
#   - every other key that the company's agents.yaml names, for the headers of its MCP servers, and
#     each agent's own key of a name agents.yaml gives in agent_headers (ERPNEXT_AGENT_AUTH gives
#     ERPNEXT_AGENT_AUTH_GUEST, ERPNEXT_AGENT_AUTH_MAIL_DRAFTER, and so on);
#   - SETUP_TERMINAL_KEY, the Hub terminal's key for setup, only when OPENWEBUI_TERMINAL_ENABLED is
#     true;
#   - SETUP_LOGO, the brand logo's path inside the setup container, when the brand has a logo file.
# Empty values are left out, so an unset secret stays unset in the container.
#
# It also writes .brand.secrets.env next to it (git-ignored by the company's .*.secrets.env rule),
# which holds the sign-in button and app name of Open WebUI when brand/brand.env has BRAND_NAME. A
# brand without a name leaves the file empty, so Open WebUI keeps its own "Continue with SSO".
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
# share <name the programs read> <key in the secrets file> [<key to use when that one is empty> ...]
share() {
    local name="$1" key value
    shift
    for key in "$@"; do
        value="$(read_secret "$key")"
        if [ -n "$value" ]; then
            printf '%s=%s\n' "$name" "$value" >> "$out"
            return
        fi
    done
}

# In a container, localhost is the container itself. A Chatwoot on this machine is the stack's own,
# which the programs reach on the edge network as http://chatwoot:3000 (the alias of its web
# service). Empty in dev means that one too.
chatwoot_url="$(read_secret CHATWOOT_URL)"
if [[ "$chatwoot_url" =~ ^https?://(localhost|127\.0\.0\.1|[^/]*\.localhost)(:[0-9]+)?(/|$) ]] \
    || { [ -z "$chatwoot_url" ] && [ "$env" = dev ]; }; then
    chatwoot_url=http://chatwoot:3000
fi
if [ -n "$chatwoot_url" ]; then
    printf 'CHATWOOT_URL=%s\n' "$chatwoot_url" >> "$out"
fi
share ERP_URL ERPNEXT_HOST_NAME
share DESK_FRONTEND_URL CHATWOOT_FRONTEND_URL
for key in CHATWOOT_ACCOUNT_ID CHATWOOT_ADMIN_TOKEN CHATWOOT_BOT_TOKEN CHATWOOT_PLATFORM_TOKEN \
    OPENAI_API_KEY QDRANT_API_KEY GOTO_CLIENT_ID GOTO_CLIENT_SECRET GOTO_PERSONAL_ACCESS_TOKEN GOTO_ACCOUNT_KEY; do
    share "$key" "$key"
done

# The programs' settings with no default. One that is empty stays out, so the program stops at
# start and names it.
for key in OPENWEBUI_HUB_TOKEN OPENWEBUI_HUB_PASSWORD OPENWEBUI_PHONE_WEBHOOK_SECRET \
    OPENWEBUI_PHONE_FALLBACK_NUMBER OPENWEBUI_DESK_CLIENT_SECRET OPENWEBUI_DESK_ROLE \
    OPENWEBUI_DESK_PUBLIC_URL OPENWEBUI_DESK_ERP_API_KEY OPENWEBUI_DESK_ERP_API_SECRET OPENWEBUI_SETUP_TOKEN; do
    share "$key" "$key"
done
# desk calls ERPNext from its container, so the internal address comes first.
share OPENWEBUI_DESK_ERP_URL OPENWEBUI_ERP_INTERNAL_URL ERPNEXT_HOST_NAME
# The browser's sign-in page is always the public address.
share OPENWEBUI_DESK_ERP_PUBLIC_URL ERPNEXT_HOST_NAME

# Setup gives an agent the terminal only while the terminal is on.
if [ "$(read_secret OPENWEBUI_TERMINAL_ENABLED)" = true ]; then
    share SETUP_TERMINAL_KEY OPENWEBUI_TERMINAL_API_KEY
fi

# Compose warns about a variable that is not set at all, and a blank one is fine.
if ! grep -q '^OTEL_ENDPOINT=' "$out"; then
    echo 'OTEL_ENDPOINT=' >> "$out"
fi

# Whether the key $1 is <NAME>_<AGENT> for a NAME of the list $2.
own_key() {
    local name
    while IFS= read -r name; do
        if [ -n "$name" ] && [[ "$1" == "${name}_"* ]]; then
            return 0
        fi
    done <<<"$2"
    return 1
}

# A key that agents.yaml names as the value of a header, such as a tunnel access key, or an agent's
# own key: a name agents.yaml gives (in agent_headers) with _<AGENT> after it.
if [ -f "$agents" ]; then
    names="$(grep -oE '\b[A-Z][A-Z0-9]*(_[A-Z0-9]+)+\b' "$agents" | sort -u || true)"
    { grep -E '^[A-Za-z_][A-Za-z0-9_]*=.+' "$file" || true; } | while IFS= read -r line; do
        key="${line%%=*}"
        if { grep -qw -- "$key" "$agents" || own_key "$key" "$names"; } && ! grep -q "^$key=" "$out"; then
            printf '%s\n' "$line" >> "$out"
        fi
    done
fi

# Open WebUI's own names come from the brand. They go in a file of their own, because compose can
# pass a variable only whole or not at all: an empty OAUTH_PROVIDER_NAME would blank the button
# instead of leaving Open WebUI's default.
brand_out="$(dirname "$out")/.brand.secrets.env"
brand_name="$("$here/../brand/value.sh" BRAND_NAME 2>/dev/null || true)"
: > "$brand_out"
if [ -n "$brand_name" ]; then
    # Compose reads env files itself: a single-quoted value is taken as it is, and one with a
    # single quote in it is double-quoted with \, " and $ escaped.
    if [[ "$brand_name" == *"'"* ]]; then
        quoted="${brand_name//\\/\\\\}"
        quoted="${quoted//\"/\\\"}"
        quoted="${quoted//\$/\\\$}"
        quoted="\"$quoted\""
    else
        quoted="'$brand_name'"
    fi
    printf 'OAUTH_PROVIDER_NAME=%s\nWEBUI_NAME=%s\n' "$quoted" "$quoted" >> "$brand_out"
fi

# The brand logo is the picture of every agent setup makes. The setup container gets brand/ at
# /brand, so SETUP_LOGO is the path inside it. No logo file means no picture: Open WebUI's default.
logo_name="$("$here/../brand/value.sh" BRAND_LOGO_FILE 2>/dev/null || true)"
if [ -n "$logo_name" ]; then
    for folder in logos .; do
        if [ -f "$here/../../brand/$folder/$logo_name" ]; then
            printf 'SETUP_LOGO=/brand/%s/%s\n' "$folder" "$logo_name" | sed 's|/\./|/|' >> "$out"
            break
        fi
    done
fi

#!/usr/bin/env bash

# shellcheck disable=SC2016
set -euo pipefail

usage="usage: site.sh <dev|prod> <site> <docker compose command> <apps>"
env="${1:?$usage}"
site="${2:?$usage}"
compose="${3:?$usage}"
apps="${4:?$usage}"
hub="$(cd "$(dirname "$0")/.." && pwd)"

bash -c "$compose ps --quiet backend" | grep -q . || { echo "The ERP is not running. Start it first." >&2; exit 1; }

value() {
    grep -m1 "^$1=" .secrets.env | cut -d= -f2- || true
}

setup_keys=(
    SMTP_HOST SMTP_PORT SMTP_USER SMTP_PASSWORD SMTP_SENDER
    S3_ENDPOINT_URL S3_REGION S3_BUCKET S3_ACCESS_KEY_ID S3_SECRET_ACCESS_KEY
    S3_BACKUP_RETENTION_DAYS S3_BACKUP_CRON
)
export DB_ROOT_PASSWORD ADMIN_PASSWORD ENCRYPTION_KEY
DB_ROOT_PASSWORD="$(value DB_ROOT_PASSWORD)"
ADMIN_PASSWORD="$(value ADMIN_PASSWORD)"
ENCRYPTION_KEY="$(value ENCRYPTION_KEY)"
for key in DB_ROOT_PASSWORD ADMIN_PASSWORD ENCRYPTION_KEY; do
    if [ -z "${!key}" ]; then
        echo "ERPNEXT_$key must be set in secrets/$env.env." >&2
        exit 1
    fi
done
for key in "${setup_keys[@]}"; do
    export "$key=$(value "$key")"
done

export BRAND_NAME BRAND_LOGO_FILE BRAND_ACCENT BRAND_GRAY
BRAND_NAME="$("$hub/brand/value.sh" BRAND_NAME)"
BRAND_ACCENT="$("$hub/brand/value.sh" BRAND_ACCENT 2>/dev/null || true)"
BRAND_GRAY="$("$hub/brand/value.sh" BRAND_GRAY 2>/dev/null || true)"
BRAND_LOGO_FILE="$("$hub/brand/value.sh" BRAND_LOGO_FILE)"
brand_logo="../brand/logos/$BRAND_LOGO_FILE"
[ -f "$brand_logo" ] || { echo "$brand_logo is missing (BRAND_LOGO_FILE in brand/brand.env)." >&2; exit 1; }

secret_of() {
    grep -m1 "^$1=" "../secrets/$env.env" | cut -d= -f2- || true
}
export HUB_API_KEY HUB_API_SECRET
HUB_API_KEY="$(secret_of OPENWEBUI_DESK_ERP_API_KEY)"
HUB_API_SECRET="$(secret_of OPENWEBUI_DESK_ERP_API_SECRET)"

export OTEL_RECEIVER OTEL_AUTH
OTEL_RECEIVER="$(value OTEL_RECEIVER)"
OTEL_AUTH="$(value OTEL_AUTH)"
OTEL_AUTH="${OTEL_AUTH#\"}"
OTEL_AUTH="${OTEL_AUTH%\"}"

agent_auth=ERPNEXT_AGENT_AUTH
export AI_AGENTS="" AI_AGENT_ROTATE="${AI_AGENT_ROTATE:-}"
open_webui_agents="" agno_agents=""
if [ -f ../open-webui/agents.yaml ]; then
    open_webui_agents="$(cd ../open-webui && just agent-keys "$env" "$agent_auth")"
fi
if [ -f ../agno/agents/__init__.py ]; then
    agno_agents="$(cd ../agno && just agent-keys "$env" "$agent_auth")"
fi
AI_AGENTS="$(printf '%s\n%s\n' "$open_webui_agents" "$agno_agents" | awk 'NF == 2' | sort -u)"
clash="$(awk '{ print $2 }' <<<"$AI_AGENTS" | sort | uniq -d | head -1)"
if [ -n "$clash" ]; then
    agents_of() { awk -v variable="$clash" -v source="$2" '$2 == variable { print "the agent " $1 " of " source }' <<<"$1"; }
    named="$( { agents_of "$open_webui_agents" open-webui/agents.yaml; agents_of "$agno_agents" agno/agents/; } | awk 'NR > 1 { printf " and " } { printf "%s", $0 }')"
    echo "${named^} give the same key name $clash. Give one of them another id." >&2
    exit 1
fi
export AGNO_URL="" ASK_AI_AGENT=""
if [ -f ../agno/agents/__init__.py ]; then
    AGNO_URL=http://agno:7777
    ASK_AI_AGENT="$(cd ../agno && just ask-ai "$env")"
fi
agent_keys=()
while read -r _agent variable; do
    [ -n "${variable:-}" ] || continue
    line="$(secret_of "$variable")"
    line="${line#\"}"
    export "$variable=${line%\"}"
    agent_keys+=("$variable")
done <<<"$AI_AGENTS"

export HUB_ERP_ENV="$env" BRAND_LOGO_PATH=/tmp/brand-logo
passed_env=(DB_ROOT_PASSWORD ADMIN_PASSWORD ENCRYPTION_KEY BRAND_NAME BRAND_LOGO_FILE BRAND_LOGO_PATH BRAND_ACCENT BRAND_GRAY
    HUB_API_KEY HUB_API_SECRET OTEL_RECEIVER OTEL_AUTH AI_AGENTS AI_AGENT_ROTATE "${agent_keys[@]}" AGNO_URL ASK_AI_AGENT HUB_ERP_ENV
    "${setup_keys[@]}")

bench() {
    local flags
    flags="$(printf ' -e %s' "${passed_env[@]}")"
    bash -c "$compose exec -T$flags -e SITE=$site backend bash -c '$1'"
}

if bench '[ -d sites/$SITE ]'; then
    echo "Site $site exists."
else
    echo "Making site $site (a few minutes)..."
    bench 'bench new-site "$SITE" --mariadb-user-host-login-scope=% --db-root-username=root \
        --db-root-password="$DB_ROOT_PASSWORD" --admin-password="$ADMIN_PASSWORD"'
    bench 'bench --site "$SITE" set-config encryption_key "$ENCRYPTION_KEY"'
fi

current_key="$(bench 'jq -r ".encryption_key // empty" sites/$SITE/site_config.json')"
if [ "$current_key" != "$ENCRYPTION_KEY" ]; then
    echo "The site's encryption key is not ERPNEXT_ENCRYPTION_KEY in secrets/$env.env." >&2
    echo "Copy the site's key into secrets/$env.env. Changing the site's key loses every saved password." >&2
    exit 1
fi

for app in $apps; do
    if bench 'bench --site "$SITE" list-apps' | grep -q "^$app\b"; then
        echo "$app is installed."
    else
        bench "bench --site \"\$SITE\" install-app $app"
    fi
done

bash -c "$compose cp $brand_logo backend:/tmp/brand-logo"
status=0
output="$(bench 'bench --site "$SITE" execute hub_erp.site_setup.run.run')" || status=$?
bash -c "$compose exec -T -u root backend rm -f /tmp/brand-logo"
[ "$status" -eq 0 ] || exit "$status"
grep -v -e '^HUB_API_PAIR ' -e '^AI_AGENT_PAIR ' -e '^TRACE_SENDER_PAIR ' -e '^RUN_NOTE_KEY ' <<<"$output" || true
new_pair="$(sed -n 's/^HUB_API_PAIR //p' <<<"$output")"
if [ -n "$new_pair" ]; then
    HUB_API_KEY="${new_pair%% *}"
    HUB_API_SECRET="${new_pair#* }"
fi
"$hub/secrets/set.sh" "$env" OPENWEBUI_DESK_ERP_API_KEY "$HUB_API_KEY"
"$hub/secrets/set.sh" "$env" OPENWEBUI_DESK_ERP_API_SECRET "$HUB_API_SECRET"
if [ -n "$new_pair" ]; then
    echo "Hub API user hub-api@erp.invalid: wrote its new key to OPENWEBUI_DESK_ERP_API_KEY and OPENWEBUI_DESK_ERP_API_SECRET in secrets/$env.env."
else
    echo "Hub API user hub-api@erp.invalid: its key is OPENWEBUI_DESK_ERP_API_KEY in secrets/$env.env."
fi

while read -r agent key secret; do
    [ -n "${secret:-}" ] || continue
    variable="$(awk -v agent="$agent" '$1 == agent { print $2 }' <<<"$AI_AGENTS")"
    "$hub/secrets/set.sh" "$env" "$variable" "\"token $key:$secret\""
    echo "AI agent $agent (hub-ai-$agent@erp.invalid): wrote its new key to $variable in secrets/$env.env."
done < <(sed -n 's/^AI_AGENT_PAIR //p' <<<"$output")

sender_pair="$(sed -n 's/^TRACE_SENDER_PAIR //p' <<<"$output")"
if [ -n "$sender_pair" ]; then
    "$hub/secrets/set.sh" "$env" ERPNEXT_OTEL_AUTH "\"token ${sender_pair%% *}:${sender_pair#* }\""
    echo "Trace sender hub-traces@erp.invalid: wrote its new key to ERPNEXT_OTEL_AUTH in secrets/$env.env."
    bash -c "$compose up --detach otel"
fi

run_note_key="$(sed -n 's/^RUN_NOTE_KEY //p' <<<"$output")"
if [ -d ../agno ] && [ -n "$run_note_key" ]; then
    if [ "$(secret_of AGNO_JWT_VERIFICATION_KEY)" != "\"$run_note_key\"" ]; then
        "$hub/secrets/set.sh" "$env" AGNO_JWT_VERIFICATION_KEY "\"$run_note_key\""
        echo "Agno: wrote the site's run note key to AGNO_JWT_VERIFICATION_KEY in secrets/$env.env. Restart Agno to use it: just agno $([ "$env" = prod ] && echo prod-up || echo up)."
    fi
fi

current=" $(awk '{ print $2 }' <<<"$AI_AGENTS" | tr '\n' ' ') "
for variable in $(grep -oE "^${agent_auth}_[A-Za-z0-9_]+=" "../secrets/$env.env" | tr -d = || true); do
    case "$current" in *" $variable "*) continue ;; esac
    "$hub/secrets/unset.sh" "$env" "$variable"
    echo "AI agent key $variable: its agent is no longer in agents.yaml or agno/agents/ and its user is off; took its line out of secrets/$env.env."
done

bench 'bench --site "$SITE" execute hub_erp.front_door.email.apply_email'

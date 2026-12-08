#!/usr/bin/env bash

# Makes the site the first time, installs the apps on it, and calls Hub Core's hub_erp site setup,
# which does the rest: the setup wizard, the brand, the Apps screen's list, the Hub's API user, each
# AI agent's user, module access and the S3 bucket, then the company app's own steps
# (hub_erp_setup_steps). Then hub_erp's email-link sign-in (the outgoing Email Account). Then writes
# the new keys of the Hub API user and the AI agents' users to secrets/<env>.env. Safe to run again. The ERP's address and the Hub's roles are not here:
# `hub_erp.front_door.setup.apply` does those (`just erpnext front-door-setup`).
# Secrets reach the container as environment variables, never on a command line.
#
#   hub/erpnext/site.sh <dev|prod> <site> <docker compose command> <apps to install, in order>
#
# Runs in the company's erpnext/ folder, where the recipes write .secrets.env.

# The bench commands are single-quoted on purpose: their $SITE and secrets expand in the container.
# shellcheck disable=SC2016
set -euo pipefail

usage="usage: site.sh <dev|prod> <site> <docker compose command> <apps>"
env="${1:?$usage}"
site="${2:?$usage}"
compose="${3:?$usage}"
apps="${4:?$usage}"
hub="$(cd "$(dirname "$0")/.." && pwd)"

# Writes .secrets.env from secrets/<env>.env, and proves the stack is up.
bash -c "$compose ps --quiet backend" | grep -q . || { echo "The ERP is not running. Start it first." >&2; exit 1; }

value() {
    grep -m1 "^$1=" .secrets.env | cut -d= -f2- || true
}

# The ERPNEXT_* keys of secrets/<env>.env (their names in .secrets.env, with the prefix off) that
# hub_erp reads. It checks them and says which one is missing.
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

# The brand (brand/brand.env): the name, the logo and the theme's two Radix scales. hub_erp reads the
# logo from the container's /tmp, so copy it in. The scales are optional: empty, hub_erp leaves Website
# Settings' Accent and Gray as they are.
export BRAND_NAME BRAND_LOGO_FILE BRAND_ACCENT BRAND_GRAY
BRAND_NAME="$("$hub/brand/value.sh" BRAND_NAME)"
BRAND_ACCENT="$("$hub/brand/value.sh" BRAND_ACCENT 2>/dev/null || true)"
BRAND_GRAY="$("$hub/brand/value.sh" BRAND_GRAY 2>/dev/null || true)"
BRAND_LOGO_FILE="$("$hub/brand/value.sh" BRAND_LOGO_FILE)"
brand_logo="../brand/logos/$BRAND_LOGO_FILE"
[ -f "$brand_logo" ] || { echo "$brand_logo is missing (BRAND_LOGO_FILE in brand/brand.env)." >&2; exit 1; }

# The Hub's API user: the hub program's desk feature reads users with this key and secret
# (OPENWEBUI_DESK_ERP_API_KEY, OPENWEBUI_DESK_ERP_API_SECRET in secrets/<env>.env). When the pair is
# not the user's, hub_erp makes a new pair and prints it; any old pair stops working.
secret_of() {
    grep -m1 "^$1=" "../secrets/$env.env" | cut -d= -f2- || true
}
export HUB_API_KEY HUB_API_SECRET
HUB_API_KEY="$(secret_of OPENWEBUI_DESK_ERP_API_KEY)"
HUB_API_SECRET="$(secret_of OPENWEBUI_DESK_ERP_API_SECRET)"

# The AI agents that sign in to the ERP as themselves: each agent of open-webui/agents.yaml that uses a
# server whose agent_headers names ERPNEXT_AGENT_AUTH, and each agent of agno/agents/ that uses
# erp_tools. Each app prints one "<agent> <variable>" line per agent (`just open-webui agent-keys`, `just
# agno agent-keys`); a failed read stops here, so no agent user is turned off by mistake. An app that is
# not in the stack has none. An agent in both apps, while it moves from one to the other, is one agent:
# one ERP user and one key, which both apps send. Each agent's key line
# (<variable>="token <key>:<secret>" in secrets/<env>.env) goes in under its own name, quotes off;
# hub_erp keeps a known pair and makes a new one when it is not the user's. AI_AGENT_ROTATE (set by
# `just erpnext agent-key-rotate`) names the one agent that gets a new pair even so; blank, none does.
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
# Each app refuses two of its own agents with one key name. Across the apps, mail-drafter and mail_drafter
# would be two ERP users with one key line.
clash="$(awk '{ print $2 }' <<<"$AI_AGENTS" | sort | uniq -d | head -1)"
if [ -n "$clash" ]; then
    agent_of() { awk -v variable="$clash" '$2 == variable { print $1 }' <<<"$1"; }
    echo "The agent $(agent_of "$open_webui_agents") of open-webui/agents.yaml and the agent $(agent_of "$agno_agents") of agno/agents/ give the same key name $clash. Give both the same id, or one another id." >&2
    exit 1
fi
# The Ask AI chat's agent: the one agno/agents/ names as ASK_AI (`just agno ask-ai`), at the stack's
# AgentOS. With no Agno app or no ASK_AI both are empty, and the chat says "Not connected yet".
export AGNO_URL="" ASK_AI_AGENT=""
if [ -f ../agno/agents/__init__.py ]; then
    ASK_AI_AGENT="$(cd ../agno && just ask-ai "$env")"
    [ -z "$ASK_AI_AGENT" ] || AGNO_URL=http://agno:7777
fi
agent_keys=()
while read -r _agent variable; do
    [ -n "${variable:-}" ] || continue
    line="$(secret_of "$variable")"
    line="${line#\"}"
    export "$variable=${line%\"}"
    agent_keys+=("$variable")
done <<<"$AI_AGENTS"

# HUB_ERP_ENV says which secrets/<env>.env the settings came from: only dev may leave some empty.
export HUB_ERP_ENV="$env" BRAND_LOGO_PATH=/tmp/brand-logo
passed_env=(DB_ROOT_PASSWORD ADMIN_PASSWORD ENCRYPTION_KEY BRAND_NAME BRAND_LOGO_FILE BRAND_LOGO_PATH BRAND_ACCENT BRAND_GRAY
    HUB_API_KEY HUB_API_SECRET AI_AGENTS AI_AGENT_ROTATE "${agent_keys[@]}" AGNO_URL ASK_AI_AGENT HUB_ERP_ENV
    "${setup_keys[@]}")

# Runs a command in the backend container. Only the names of the settings are on the command line.
bench() {
    local flags
    flags="$(printf ' -e %s' "${passed_env[@]}")"
    bash -c "$compose exec -T$flags -e SITE=$site backend bash -c '$1'"
}

# The encryption key goes in before anything saves a password field, so every one is encrypted
# with the key kept in secrets/<env>.env.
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

# The apps, in the company's order (site_apps in erpnext/justfile): the ones in apps.json, then the
# ones its Dockerfile adds. hub_erp comes before the company's app, which needs it (required_apps):
# a site made before the image had hub_erp gets it here. install-app skips none, so check first.
for app in $apps; do
    if bench 'bench --site "$SITE" list-apps' | grep -q "^$app\b"; then
        echo "$app is installed."
    else
        bench "bench --site \"\$SITE\" install-app $app"
    fi
done

# Everything else is hub_erp's site setup, with the company app's steps (hub_erp_setup_steps). Its
# progress goes to stderr, which shows here. Its lines on stdout are the new keys of the Hub API user and
# the AI agents' users, when it has any, and the public key of the site's run notes.
bash -c "$compose cp $brand_logo backend:/tmp/brand-logo"
# `compose cp` makes the copy root's, and the sticky /tmp does not let the frappe user delete it,
# so root removes it, even when the setup fails.
status=0
output="$(bench 'bench --site "$SITE" execute hub_erp.site_setup.run.run')" || status=$?
bash -c "$compose exec -T -u root backend rm -f /tmp/brand-logo"
[ "$status" -eq 0 ] || exit "$status"
grep -v -e '^HUB_API_PAIR ' -e '^AI_AGENT_PAIR ' -e '^RUN_NOTE_KEY ' <<<"$output" || true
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

# Each AI agent's new pair goes to its own variable; a kept pair is not written again. Never echo a pair.
while read -r agent key secret; do
    [ -n "${secret:-}" ] || continue
    variable="$(awk -v agent="$agent" '$1 == agent { print $2 }' <<<"$AI_AGENTS")"
    "$hub/secrets/set.sh" "$env" "$variable" "\"token $key:$secret\""
    echo "AI agent $agent (hub-ai-$agent@erp.invalid): wrote its new key to $variable in secrets/$env.env."
done < <(sed -n 's/^AI_AGENT_PAIR //p' <<<"$output")

# Agno signs in only a run note this site signed (hub_erp/ai_agents/run_note.py): it gets the site's
# public key, made from the site's encryption key. It is no secret; the private key never leaves the site.
# Agno takes a new value at its next start.
run_note_key="$(sed -n 's/^RUN_NOTE_KEY //p' <<<"$output")"
if [ -d ../agno ] && [ -n "$run_note_key" ]; then
    if [ "$(secret_of AGNO_JWT_VERIFICATION_KEY)" != "\"$run_note_key\"" ]; then
        "$hub/secrets/set.sh" "$env" AGNO_JWT_VERIFICATION_KEY "\"$run_note_key\""
        echo "Agno: wrote the site's run note key to AGNO_JWT_VERIFICATION_KEY in secrets/$env.env. Restart Agno to use it: just agno $([ "$env" = prod ] && echo prod-up || echo up)."
    fi
fi

# The key line of an agent no longer in agents.yaml or agno/agents/ goes: site setup has just turned its
# user off, so the key no longer works. Only the ERPNEXT_AGENT_AUTH_<AGENT> lines this script writes; never another key.
current=" $(awk '{ print $2 }' <<<"$AI_AGENTS" | tr '\n' ' ') "
for variable in $(grep -oE "^${agent_auth}_[A-Za-z0-9_]+=" "../secrets/$env.env" | tr -d = || true); do
    case "$current" in *" $variable "*) continue ;; esac
    "$hub/secrets/unset.sh" "$env" "$variable"
    echo "AI agent key $variable: its agent is no longer in agents.yaml or agno/agents/ and its user is off; took its line out of secrets/$env.env."
done

# Email-link sign-in: the outgoing Email Account and the System Settings. Password sign-in stays on
# here; hub_erp.front_door.passwords.lock_passwords turns it off at the cutover.
bench 'bench --site "$SITE" execute hub_erp.front_door.email.apply_email'

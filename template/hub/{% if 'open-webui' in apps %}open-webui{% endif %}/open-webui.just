import '../just/app.just'
import '../just/hub-files.just'

dev := "../hub/open-webui/env.sh dev .secrets.env agents.yaml && docker compose --project-directory . --file ../hub/open-webui/compose.yaml" + override + " --env-file .secrets.env $(../hub/open-webui/terminal-profile.sh) $(../hub/open-webui/ms365-mail-profile.sh)"
prod := "../hub/open-webui/env.sh prod .secrets.env agents.yaml && docker compose --project-directory . --file ../hub/open-webui/compose.yaml --file ../hub/open-webui/compose.prod.yaml" + override + " --env-file .secrets.env $(../hub/open-webui/terminal-profile.sh) $(../hub/open-webui/ms365-mail-profile.sh)"

# Local dev: start the shared database server, then Open WebUI and the hub program.
up: _edge
    cd ../postgres && just up
    just _up dev

# Local dev: stop everything and delete Open WebUI's data, its database, the GoTo call stats database and the Hub terminal's home folder.
down:
    {{dev}} --profile setup --profile terminal --profile ms365-mail down --volumes --remove-orphans
    cd ../postgres && just drop openwebui && just drop goto_call_stats

# Local dev: show the containers.
status:
    {{dev}} ps

# Local dev: follow the logs.
logs:
    {{dev}} logs --follow --tail=100

# Make or update the service accounts, groups, models, tool connections and Python tools.
setup env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    agents="$(just agent-keys {{env}})"
    agent_keys=""
    while read -r _agent variable; do
        [ -n "${variable:-}" ] || continue
        line="$(grep -m1 "^$variable=" ../secrets/{{env}}.env | cut -d= -f2- || true)"
        line="${line#\"}"
        export "$variable=${line%\"}"
        agent_keys+=" -e $variable"
    done <<<"$agents"

    status=0
    keys="$(bash -c "$compose --profile setup run --rm --no-deps -T$agent_keys setup")" || status=$?
    while IFS= read -r line; do
        case "$line" in
            OPENWEBUI_*_TOKEN=*|OPENWEBUI_*_PASSWORD=*) ../hub/secrets/set.sh "{{env}}" "${line%%=*}" "${line#*=}" ;;
        esac
    done <<<"$keys"
    just _up {{env}}
    if [ "$status" -ne 0 ]; then
        echo "Setup could not apply every item. Read the lines above, fix them, and run it again." >&2
    fi
    exit "$status"

# List the agents that send their own key for NAME.
agent-keys env="dev" name="":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        ../hub/registry/with-registry.sh prod --hub-core-only \
            bash -c '{{prod}} --profile setup run --rm --no-deps -T setup agent-keys {{name}}'
    else
        bash -c '{{dev}} --profile setup run --rm --no-deps -T setup agent-keys {{name}}'
    fi

# Check the docs and agents.yaml against the doc head format.
docs-check:
    python3 ../hub/open-webui/docs_check.py agents.yaml

# Check that Open WebUI and each feature of the hub program answer.
check env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    export CHECK_API_KEY
    CHECK_API_KEY="$(grep -m1 '^OPENWEBUI_SETUP_TOKEN=' ../secrets/{{env}}.env | cut -d= -f2- || true)"
    ../hub/open-webui/check.sh "$compose"

# Production: start Open WebUI and the hub program. Needs `just postgres prod-up` first.
prod-up: _edge _db
    ../hub/registry/with-registry.sh prod --hub-core-only just _up prod

# Production: pull the images again, restart, and remove the old image versions that no container uses.
prod-update: _edge _db
    #!/usr/bin/env bash
    set -euo pipefail
    ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} --profile setup pull && just _up prod'

    for repo in ghcr.io/lateef-khan/hub-agents ghcr.io/lateef-khan/hub-open-webui ghcr.io/lateef-khan/hub-terminal ghcr.io/lateef-khan/hub-ms365-mail; do
        docker images --format '{{{{.Repository}} {{{{.Tag}}' "$repo"
    done \
        | awk -v now="$HUB_CORE_VERSION" '$2 != now { print $1 ":" $2 }' \
        | xargs -r docker rmi >/dev/null 2>&1 || true

# Production: stop everything. Keeps the data volumes, also the Hub terminal's.
prod-down:
    {{prod}} --profile setup --profile terminal --profile ms365-mail down

# Production: show the containers.
prod-status:
    {{prod}} ps

# Production: follow the logs.
prod-logs:
    {{prod}} logs --follow --tail=100

# Start Open WebUI and the hub program, and say which features of the program are off and why.
_up env:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    bash -c "$compose up --detach --wait --wait-timeout 300 --remove-orphans open-webui hub-agents"
    enabled="$(grep -m1 '^TERMINAL_ENABLED=' .secrets.env | cut -d= -f2- || true)"
    if [ -n "$(../hub/open-webui/terminal-profile.sh)" ]; then
        bash -c "$compose up --detach --wait --wait-timeout 300 open-terminal" \
            || echo "open-terminal did not start. Read: just open-webui logs" >&2
    else
        if [ "$enabled" = true ]; then
            echo "open-terminal is off: OPENWEBUI_TERMINAL_API_KEY is not set in secrets/{{env}}.env" >&2
        fi
        bash -c "$compose --profile terminal rm --stop --force open-terminal" >/dev/null 2>&1 || true
    fi
    if [ -n "$(../hub/open-webui/ms365-mail-profile.sh)" ]; then
        bash -c "$compose up --detach --wait --wait-timeout 300 ms365-mail" \
            || echo "ms365-mail did not start. Read: just open-webui logs" >&2
    else
        missing="$(../hub/open-webui/ms365-mail-profile.sh --missing | paste -sd, -)"
        if [ -n "$missing" ]; then
            echo "ms365-mail is off: not set in secrets/{{env}}.env: ${missing//,/, }" >&2
        fi
        bash -c "$compose --profile ms365-mail rm --stop --force ms365-mail" >/dev/null 2>&1 || true
    fi
    health="$(bash -c "$compose exec -T open-webui curl --silent --max-time 10 http://hub-agents:8801/health" || true)"
    if [ -n "$health" ]; then
        jq -r '.features | to_entries[] | select(.value.state != "running") | "hub-agents: \(.key) is \(.value.state): \(.value.reason // "not started yet")"' <<<"$health" >&2 || true
    fi

# Production: the shared database server must answer first.
_db:
    @docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null || { echo "The database is not running. Start it first: just postgres prod-up" >&2; exit 1; }

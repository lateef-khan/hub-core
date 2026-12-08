# Open WebUI (staff chat) and the Hub's one program, hub-agents: the chats, phone, knowledge search,
# the call log and staff sign-in side by side, and setup. open-webui/justfile imports this file:
# `just open-webui <recipe>`.
#
# Local dev and production use different compose projects, so `down` can never touch the production
# volume. Open WebUI keeps its data in the shared Postgres server (postgres/databases.tsv), so
# `up` starts that first. The program is the hub-agents image, and Open WebUI is Hub Core's hub-open-webui
# image (the stock one plus LiteLLM), both at the Hub Core release in .copier-answers.yml (_commit).
#
# Order on a server: `just erpnext setup`, `just open-webui up`, `just open-webui setup`. Setup makes
# the hub account's API key, and the chats and phone come on once it is in secrets/<env>.env. A feature
# whose settings are missing stays off and the others run: `up` says which and why.

import '../just/app.just'
import '../just/hub-files.just'

# Each command first writes this app's settings and secrets from secrets/<env>.env into .secrets.env
# (hub/open-webui/env.sh). The Hub terminal is part of every command while it is on
# (hub/open-webui/terminal-profile.sh), and left out while it is off; the Microsoft 365 mail server is the
# same (hub/open-webui/ms365-mail-profile.sh).
dev := "../hub/open-webui/env.sh dev .secrets.env agents.yaml && docker compose --project-directory . --file ../hub/open-webui/compose.yaml" + override + " --env-file .secrets.env $(../hub/open-webui/terminal-profile.sh) $(../hub/open-webui/ms365-mail-profile.sh)"
prod := "../hub/open-webui/env.sh prod .secrets.env agents.yaml && docker compose --project-directory . --file ../hub/open-webui/compose.yaml --file ../hub/open-webui/compose.prod.yaml" + override + " --env-file .secrets.env $(../hub/open-webui/terminal-profile.sh) $(../hub/open-webui/ms365-mail-profile.sh)"

# Local dev: start the shared database server, then Open WebUI and the hub program.
up: _edge
    cd ../postgres && just up
    just _up dev

# The shared database server keeps running.
# Local dev: stop everything and delete Open WebUI's data folder, its database and GoTo call
# stats' database, and the Hub terminal's home folder.
down:
    {{dev}} --profile setup --profile terminal --profile ms365-mail down --volumes --remove-orphans
    cd ../postgres && just drop openwebui && just drop goto_call_stats

# Local dev: show the containers.
status:
    {{dev}} ps

# Local dev: follow the logs.
logs:
    {{dev}} logs --follow --tail=100

# Make Open WebUI match agents.yaml (hub/open-webui/compose.yaml, service setup). The program prints
# the service accounts' keys and passwords as KEY=value lines; this writes each into
# secrets/<env>.env, then makes the hub program again so it signs in with them. A password that is
# already there is kept, so a running program stays signed in. Safe to run again. Needs OPENWEBUI_SETUP_TOKEN, an
# administrator's API key (Settings > Account > API keys, after the first administrator signs in).
# Make or update the service accounts, groups, models, tool connections and Python tools.
setup env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    # Each agent's own header value (agent_headers in agents.yaml) goes in under its own name, quotes
    # off. Only the names are on the command line.
    agents="$(just agent-keys {{env}})"
    agent_keys=""
    while read -r _agent variable; do
        [ -n "${variable:-}" ] || continue
        line="$(grep -m1 "^$variable=" ../secrets/{{env}}.env | cut -d= -f2- || true)"
        line="${line#\"}"
        export "$variable=${line%\"}"
        agent_keys+=" -e $variable"
    done <<<"$agents"

    # The program exits 1 when an item failed, but it still prints the keys it made.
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

# The agents of agents.yaml that sign in to a server as themselves: one "<agent> <variable>" line for each
# agent that uses a server whose agent_headers names NAME, or any agent_headers name when NAME is empty
# (the hub program's `agent-keys`). It reads agents.yaml only, so it needs no Open WebUI and no
# administrator key. `just erpnext setup` calls it with ERPNEXT_AGENT_AUTH to make each agent's ERP
# user, and `setup` calls it to pass each agent's key to the program. In production it is logged in to
# ghcr.io with Hub Core's key only (hub/registry/with-registry.sh), because the hub-agents image is
# private and may not be on the server yet. Only the lines go to stdout.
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

# Check the docs beside agents.yaml and the agents that have `serves:` against the doc head format the
# doc router reads (Hub Core's docs/open-webui/doc-heads.md): one line per problem, and exit 1 when there
# is one. It runs on this computer's python3, which needs PyYAML and pydantic. It reads files only.
# Check the docs and agents.yaml against the doc head format.
docs-check:
    python3 ../hub/open-webui/docs_check.py agents.yaml

# Prove Open WebUI and each feature of the hub program answer, the model list is there, and the
# phone webhook refuses an unsigned POST. The administrator's API key goes to check.sh in its environment, never on a
# command line, where anyone on the host could read it.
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

# Production: start the shared database server's client side: Open WebUI and the hub program. Needs
# `just postgres prod-up` first. Logged in to ghcr.io with Hub Core's key only
# (hub/registry/with-registry.sh), because the hub-agents image is private.
prod-up: _edge _db
    ../hub/registry/with-registry.sh prod --hub-core-only just _up prod

# Production: pull the images again and restart, logged in to ghcr.io with Hub Core's key only
# (hub/registry/with-registry.sh).
# Then removes the other versions of the hub-agents, hub-open-webui, hub-terminal and hub-ms365-mail images that no container uses.
prod-update: _edge _db
    #!/usr/bin/env bash
    set -euo pipefail
    ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} --profile setup pull && just _up prod'

    # docker rmi refuses an image that a container, running or stopped, still uses. A failed removal does not fail the update.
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

# Starts Open WebUI and the hub program, and says which features of the program are off and why. A
# feature whose settings are missing stays off and the others run; the program does not stop for one.
# The Hub terminal and the Microsoft 365 mail server are the same: each starts when it is on, is stopped
# when it is off, and if it cannot start the rest still runs.
_up env:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    bash -c "$compose up --detach --wait --wait-timeout 300 --remove-orphans open-webui hub-agents"
    # .secrets.env was written by the command above.
    enabled="$(grep -m1 '^TERMINAL_ENABLED=' .secrets.env | cut -d= -f2- || true)"
    if [ -n "$(../hub/open-webui/terminal-profile.sh)" ]; then
        bash -c "$compose up --detach --wait --wait-timeout 300 open-terminal" \
            || echo "open-terminal did not start. Read: just open-webui logs" >&2
    else
        if [ "$enabled" = true ]; then
            echo "open-terminal is off: OPENWEBUI_TERMINAL_API_KEY is not set in secrets/{{env}}.env" >&2
        fi
        # A terminal that ran before it was turned off is stopped. Its home folder stays.
        bash -c "$compose --profile terminal rm --stop --force open-terminal" >/dev/null 2>&1 || true
    fi
    # The mail server: the same, and it names each of its four settings that is empty.
    if [ -n "$(../hub/open-webui/ms365-mail-profile.sh)" ]; then
        bash -c "$compose up --detach --wait --wait-timeout 300 ms365-mail" \
            || echo "ms365-mail did not start. Read: just open-webui logs" >&2
    else
        missing="$(../hub/open-webui/ms365-mail-profile.sh --missing | paste -sd, -)"
        if [ -n "$missing" ]; then
            echo "ms365-mail is off: not set in secrets/{{env}}.env: ${missing//,/, }" >&2
        fi
        # A mail server that ran before it was turned off is stopped.
        bash -c "$compose --profile ms365-mail rm --stop --force ms365-mail" >/dev/null 2>&1 || true
    fi
    # The hub program's /health, read from the Open WebUI container, which is on the same network.
    health="$(bash -c "$compose exec -T open-webui curl --silent --max-time 10 http://hub-agents:8801/health" || true)"
    if [ -n "$health" ]; then
        jq -r '.features | to_entries[] | select(.value.state != "running") | "hub-agents: \(.key) is \(.value.state): \(.value.reason // "not started yet")"' <<<"$health" >&2 || true
    fi

# Production: the shared database server must answer first.
_db:
    @docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null || { echo "The database is not running. Start it first: just postgres prod-up" >&2; exit 1; }

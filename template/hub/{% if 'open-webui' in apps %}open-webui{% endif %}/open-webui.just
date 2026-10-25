# Open WebUI (staff chat) and the Hub's AI programs: glue, sideband, kb, calls, desk and setup.
# open-webui/justfile imports this file: `just open-webui <recipe>`.
#
# Local dev and production use different compose projects, so `down` can never touch the production
# volume. Open WebUI keeps its data in the shared Postgres server (postgres/databases.tsv), so
# `up` starts that first. The programs are the hub-agents image at the Hub Core release in
# Directory.Build.props.
#
# Order on a server: `just erpnext setup`, `just open-webui up`, `just open-webui setup`. Setup
# makes the programs' API keys, so glue and sideband start after it; calls and desk start as soon as
# their keys are in secrets/<env>.env.

import '../just/app.just'
import '../just/hub-files.just'

# Each command first writes this app's settings and secrets from secrets/<env>.env into .secrets.env
# (hub/open-webui/env.sh).
dev := "../hub/open-webui/env.sh dev .secrets.env agents.yaml && docker compose --project-directory . --file ../hub/open-webui/compose.yaml" + override + " --env-file .secrets.env"
prod := "../hub/open-webui/env.sh prod .secrets.env agents.yaml && docker compose --project-directory . --file ../hub/open-webui/compose.yaml --file ../hub/open-webui/compose.prod.yaml" + override + " --env-file .secrets.env"
# The programs that wait for their keys: glue and sideband (agents), calls, and desk.
programs := "--profile agents --profile calls --profile desk"

# Local dev: start the shared database server, then Open WebUI and every program whose keys are set.
up: _edge
    cd ../postgres && just up
    just _up dev

# The shared database server keeps running.
# Local dev: stop everything and delete Open WebUI's data folder and its database.
down:
    {{dev}} {{programs}} --profile setup down --volumes --remove-orphans
    cd ../postgres && just drop openwebui

# Local dev: show the containers.
status:
    {{dev}} {{programs}} ps

# Local dev: follow the logs.
logs:
    {{dev}} {{programs}} logs --follow --tail=100

# Make Open WebUI match agents.yaml (hub/open-webui/compose.yaml, service setup). The program prints
# the service accounts' keys as KEY=value lines; this writes each into secrets/<env>.env, then starts
# the programs that were waiting for them. Safe to run again. Needs OPENWEBUI_SETUP_TOKEN, an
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
    # The program exits 1 when an item failed, but it still prints the keys it made.
    status=0
    keys="$(bash -c "$compose --profile setup run --rm --no-deps -T setup")" || status=$?
    while IFS= read -r line; do
        case "$line" in
            OPENWEBUI_*_TOKEN=*) ../hub/secrets/set.sh "{{env}}" "${line%%=*}" "${line#*=}" ;;
        esac
    done <<<"$keys"
    just _up {{env}}
    if [ "$status" -ne 0 ]; then
        echo "Setup could not apply every item. Read the lines above, fix them, and run it again." >&2
    fi
    exit "$status"

# Prove each running service answers, the model list is there, and the phone webhook refuses an
# unsigned POST. The administrator's API key goes to check.sh in its environment, never on a
# command line, where anyone on the host could read it.
check env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}} {{programs}}'
    else
        compose='{{dev}} {{programs}}'
    fi
    export CHECK_API_KEY
    CHECK_API_KEY="$(grep -m1 '^OPENWEBUI_SETUP_TOKEN=' ../secrets/{{env}}.env | cut -d= -f2- || true)"
    ../hub/open-webui/check.sh "$compose"

# Production: start the shared database server's client side: Open WebUI and every program whose keys
# are set. Needs `just postgres prod-up` first.
prod-up: _edge _db
    just _up prod

# Production: pull the images again and restart.
prod-update: _edge _db
    #!/usr/bin/env bash
    set -euo pipefail
    bash -c '{{prod}} {{programs}} --profile setup pull'
    just _up prod

# Production: stop everything. Keeps the data volume.
prod-down:
    {{prod}} {{programs}} --profile setup down

# Production: show the containers.
prod-status:
    {{prod}} {{programs}} ps

# Production: follow the logs.
prod-logs:
    {{prod}} {{programs}} logs --follow --tail=100

# Starts Open WebUI and the knowledge search, and each other program whose keys are in the secrets
# file, with its profile: glue and sideband need the API keys that `setup` writes, calls needs GoTo's
# keys, desk needs its role and public address (`just secrets init` makes its client secret).
_up env:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    file="../secrets/{{env}}.env"
    has() { grep -q "^$1=." "$file"; }
    services=(open-webui kb)
    profiles=()
    if has OPENWEBUI_GLUE_TOKEN && has OPENWEBUI_SIDEBAND_TOKEN; then
        services+=(glue sideband)
        profiles+=(--profile agents)
    else
        echo "glue and sideband wait for their API keys: run 'just open-webui setup'." >&2
    fi
    if has GOTO_CLIENT_ID; then
        services+=(calls)
        profiles+=(--profile calls)
    else
        echo "calls waits for GOTO_CLIENT_ID in secrets/{{env}}.env." >&2
    fi
    if has OPENWEBUI_DESK_ROLE && has OPENWEBUI_DESK_PUBLIC_URL; then
        services+=(desk)
        profiles+=(--profile desk)
    else
        echo "desk waits for OPENWEBUI_DESK_ROLE and OPENWEBUI_DESK_PUBLIC_URL in secrets/{{env}}.env." >&2
    fi
    bash -c "$compose ${profiles[*]} up --detach --wait --wait-timeout 300 ${services[*]}"

# Production: the shared database server must answer first.
_db:
    @docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null || { echo "The database is not running. Start it first: just postgres prod-up" >&2; exit 1; }

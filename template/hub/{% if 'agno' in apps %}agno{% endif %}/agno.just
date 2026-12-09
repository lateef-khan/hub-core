
import '../just/app.just'
import '../just/hub-files.just'

dev := "../hub/secrets/export.sh dev AGNO_ .secrets.env && docker compose --project-directory . --file ../hub/agno/compose.yaml" + override + " --env-file .secrets.env"
prod := "../hub/secrets/export.sh prod AGNO_ .secrets.env && docker compose --project-directory . --file ../hub/agno/compose.yaml --file ../hub/agno/compose.prod.yaml" + override + " --env-file .secrets.env"

up: (_key "dev") _edge _ask-ai-network (_agent-keys-file "dev")
    cd ../postgres && just up
    {{dev}} up --detach --wait --wait-timeout 300

down:
    {{dev}} down --remove-orphans
    cd ../postgres && just drop agno

status:
    {{dev}} ps

logs:
    {{dev}} logs --follow --tail=100

prod-up: (_key "prod") _edge _ask-ai-network _db (_agent-keys-file "prod")
    ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} up --detach --wait --wait-timeout 300'

prod-update: (_key "prod") _edge _ask-ai-network _db (_agent-keys-file "prod")
    ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} up --detach --wait --wait-timeout 300 --pull always'
    ../hub/registry/prune-images.sh ghcr.io/lateef-khan/hub-agno "$HUB_IMAGE_KEEP"

prod-down:
    {{prod}} down

prod-status:
    {{prod}} ps

prod-logs:
    {{prod}} logs --follow --tail=100

agent-keys env="dev" name="":
    @just _tools {{env}} tools python -m app.agent_keys {{name}}

ask-ai env="dev":
    @just _tools {{env}} tools python -m app.ask_ai

check env="dev":
    @just _tools {{env}} tools python -m app.check

test env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ ! -d tests ]; then
        echo "agno/tests/ is missing: no test to run."
        exit 0
    fi
    just _tools {{env}} -v ./tests:/srv/agno/tests:ro tools python -m unittest discover --start-directory tests

_tools env +args:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} --profile tools run --rm -T {{args}}'
    else
        bash -c '{{dev}} --profile tools run --rm -T {{args}}'
    fi

_agent-keys-file env:
    #!/usr/bin/env bash
    set -euo pipefail
    agents=""
    if [ -f agents/__init__.py ]; then
        agents="$(just agent-keys {{env}})"
    fi
    lines=""
    while read -r agent variable; do
        [ -n "${variable:-}" ] || continue
        line="$(grep -m1 "^$variable=" ../secrets/{{env}}.env || true)"
        value="${line#*=}"
        if [ -z "$value" ] || [ "$value" = '""' ] || [ "$value" = "''" ]; then
            echo "The agent $agent sends its own key $variable, which is not set in secrets/{{env}}.env. Its service's setup writes it first (the ERP's: just erpnext setup {{env}})." >&2
            exit 1
        fi
        lines+="$line"$'\n'
    done <<<"$agents"
    umask 077
    printf '%s' "$lines" > .agent-keys.secrets.env

_key env:
    @grep -m1 '^AGNO_JWT_VERIFICATION_KEY=' ../secrets/{{env}}.env | grep -qvE "=([\"']{2})?\$" || { echo "Agno does not start without the ERP's public key AGNO_JWT_VERIFICATION_KEY in secrets/{{env}}.env. The ERP's setup writes it first: just erpnext setup {{env}}" >&2; exit 1; }

_db:
    @docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null || { echo "The database is not running. Start it first: just postgres prod-up" >&2; exit 1; }

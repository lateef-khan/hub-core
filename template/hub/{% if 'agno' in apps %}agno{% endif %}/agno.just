# Agno's AgentOS: Hub Core's hub-agno image, with the company's agents of agno/agents/. agno/justfile
# imports this file: `just agno <recipe>`. hub/README.md, "Agno", says how to turn it on and how to write
# an agent.
#
# Local dev and production use different compose projects, so `down` can never touch the production
# data. It keeps its data in the shared Postgres server (postgres/databases.tsv), so `up` starts that
# first. The image is at the Hub Core release in .copier-answers.yml (_commit).

import '../just/app.just'
import '../just/hub-files.just'

# Each command first writes the AGNO_ keys of secrets/<env>.env into .secrets.env, without the prefix.
dev := "../hub/secrets/export.sh dev AGNO_ .secrets.env && docker compose --project-directory . --file ../hub/agno/compose.yaml" + override + " --env-file .secrets.env"
prod := "../hub/secrets/export.sh prod AGNO_ .secrets.env && docker compose --project-directory . --file ../hub/agno/compose.yaml --file ../hub/agno/compose.prod.yaml" + override + " --env-file .secrets.env"

# Local dev: start the shared database server, then the AgentOS.
up: (_key "dev") _edge _ask-ai-network (_agent-keys-file "dev")
    cd ../postgres && just up
    {{dev}} up --detach --wait --wait-timeout 300

# The shared database server keeps running.
# Local dev: stop the AgentOS and delete its database.
down:
    {{dev}} down --remove-orphans
    cd ../postgres && just drop agno

# Local dev: show the container.
status:
    {{dev}} ps

# Local dev: follow the logs.
logs:
    {{dev}} logs --follow --tail=100

# Production: start the AgentOS. Needs `just postgres prod-up` first. Logged in to ghcr.io with Hub
# Core's key only (hub/registry/with-registry.sh), because the hub-agno image is private.
prod-up: (_key "prod") _edge _ask-ai-network _db (_agent-keys-file "prod")
    ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} up --detach --wait --wait-timeout 300'

# Production: pull the image again and restart, logged in to ghcr.io with Hub Core's key only. Then
# delete the server's older hub-agno images past image_keep, except an image a container uses.
prod-update: (_key "prod") _edge _ask-ai-network _db (_agent-keys-file "prod")
    ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} up --detach --wait --wait-timeout 300 --pull always'
    ../hub/registry/prune-images.sh ghcr.io/lateef-khan/hub-agno "$HUB_IMAGE_KEEP"

# Production: stop the AgentOS. Keeps its database.
prod-down:
    {{prod}} down

# Production: show the container.
prod-status:
    {{prod}} ps

# Production: follow the logs.
prod-logs:
    {{prod}} logs --follow --tail=100

# The agents of agno/agents/ that send their own key: one "<agent> <NAME>_<AGENT>" line for each agent
# with a toolkit that sends its own key of NAME, or of any name when NAME is empty (the image's `python -m
# app.agent_keys`, the same lines as `just open-webui agent-keys`). It only imports the agents, on no
# network, so it needs no database, no ERP key and no ERP. `just erpnext setup` calls it with
# ERPNEXT_AGENT_AUTH to make each agent's ERP user (erp_tools), and `up`, `prod-up` and `prod-update` call
# it to pass each agent's keys in. Only the lines go to stdout.
# List the agents that send their own key.
agent-keys env="dev" name="":
    @just _tools {{env}} tools python -m app.agent_keys {{name}}

# The id of the agent agno/agents/ names as ASK_AI, which the ERP's Ask AI chat talks to, or nothing (the
# image's `python -m app.ask_ai`). Like agent-keys, it only imports the agents, on no network. `just erpnext
# setup` calls it to connect the chat. Only the id goes to stdout.
# Show the Ask AI agent.
ask-ai env="dev":
    @just _tools {{env}} tools python -m app.ask_ai

# Import every agent of agno/agents/ and build the AgentOS app, on no network, with the settings of
# secrets/<env>.env. A bad import or a bad argument fails it, so run it after each `copier update`: it
# tries the new Agno version before a deploy.
# Check that the agents import and the AgentOS builds.
check env="dev":
    @just _tools {{env}} tools python -m app.check

# Run agno/tests/test_*.py with Python's unittest, in the image with the agents, on no network.
# Run the company's agent tests.
test env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ ! -d tests ]; then
        echo "agno/tests/ is missing: no test to run."
        exit 0
    fi
    just _tools {{env}} -v ./tests:/srv/agno/tests:ro tools python -m unittest discover --start-directory tests

# `docker compose run --rm -T <args>` with the tools service (hub/agno/compose.yaml). In production it is
# logged in to ghcr.io with Hub Core's key only, because the hub-agno image is private and may not be on
# the server yet.
_tools env +args:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} --profile tools run --rm -T {{args}}'
    else
        bash -c '{{dev}} --profile tools run --rm -T {{args}}'
    fi

# Write .agent-keys.secrets.env, which compose passes into the AgentOS: the line in secrets/<env>.env of
# each key `agent-keys` lists, and no other. A missing one stops the start and names it.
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
        if [ -z "${line#*=}" ]; then
            echo "The agent $agent sends its own key $variable, which is not set in secrets/{{env}}.env. Its service's setup writes it first (the ERP's: just erpnext setup {{env}})." >&2
            exit 1
        fi
        lines+="$line"$'\n'
    done <<<"$agents"
    umask 077
    printf '%s' "$lines" > .agent-keys.secrets.env

# Agno signs in only a run note the ERP signed, and checks it with the ERP's public key, so a start refuses
# without that key.
_key env:
    @grep -qE '^AGNO_JWT_VERIFICATION_KEY=.+' ../secrets/{{env}}.env || { echo "Agno does not start without the ERP's public key AGNO_JWT_VERIFICATION_KEY in secrets/{{env}}.env. The ERP's setup writes it first: just erpnext setup {{env}}" >&2; exit 1; }

# Production: the shared database server must answer first.
_db:
    @docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null || { echo "The database is not running. Start it first: just postgres prod-up" >&2; exit 1; }

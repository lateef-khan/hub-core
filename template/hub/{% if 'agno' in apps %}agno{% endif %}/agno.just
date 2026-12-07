# Agno's AgentOS: Hub Core's hub-agno image, with no agent yet. agno/justfile imports this file:
# `just agno <recipe>`. hub/README.md, "Agno", says how to turn it on.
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
up: (_key "dev") _edge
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
prod-up: (_key "prod") _edge _db
    ../hub/registry/with-registry.sh prod --hub-core-only bash -c '{{prod}} up --detach --wait --wait-timeout 300'

# Production: pull the image again and restart, logged in to ghcr.io with Hub Core's key only. Then
# delete the server's older hub-agno images past image_keep, except an image a container uses.
prod-update: (_key "prod") _edge _db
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

# Agno has no auth without its key, so a start refuses without it.
_key env:
    @grep -qE '^AGNO_OS_SECURITY_KEY=.+' ../secrets/{{env}}.env || { echo "Agno does not start without its key: set AGNO_OS_SECURITY_KEY in secrets/{{env}}.env (openssl rand -hex 32)." >&2; exit 1; }

# Production: the shared database server must answer first.
_db:
    @docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null || { echo "The database is not running. Start it first: just postgres prod-up" >&2; exit 1; }

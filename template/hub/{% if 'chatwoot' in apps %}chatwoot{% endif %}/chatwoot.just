# Chatwoot's (the Desk's) recipes. chatwoot/justfile imports this file: `just chatwoot <recipe>`.
#
# Local dev and production use different compose projects, so `down` can never touch the
# production volumes. The image is the company's chatwoot/Dockerfile; it takes Hub Core's Desk
# files at the pinned version (hub/just/hub-files.just). hub/chatwoot/build.sh builds it: on a laptop
# for local dev, and in CI for a release (`just images-release`). The server only pulls the release's
# image, and compose only runs it (hub/just/app-image.just).

import '../just/app.just'
import '../just/app-image.just'
import '../just/hub-files.just'

# Each command first writes this app's settings and secrets from secrets/<env>.env into .secrets.env.
# The Hub's own CHATWOOT_ keys (its names for Chatwoot, and the admin token that only `setup` uses)
# are never the container's.
hub_keys := "CHATWOOT_ADMIN_TOKEN CHATWOOT_URL CHATWOOT_ACCOUNT_ID CHATWOOT_BOT_TOKEN CHATWOOT_PLATFORM_TOKEN"
dev := "../hub/secrets/export.sh dev CHATWOOT_ .secrets.env " + hub_keys + " && docker compose --project-directory . --file ../hub/chatwoot/compose.yaml" + override + " --env-file .secrets.env"
prod := "../hub/secrets/export.sh prod CHATWOOT_ .secrets.env " + hub_keys + " && docker compose --project-directory . --file ../hub/chatwoot/compose.yaml --file ../hub/chatwoot/compose.prod.yaml" + override + " --env-file .secrets.env"

# Local dev: start the shared database server, then Chatwoot, and wait.
up: _edge (_build "dev")
    cd ../postgres && just up
    {{dev}} up --detach
    just _wait "{{dev}}"
    echo "Chatwoot is ready on http://localhost:$(grep -oP '^HOST_PORT=\K.+' .secrets.env || echo 53000)."

# The shared database server keeps running.
# Local dev: stop and delete everything local: redis, uploads, and Chatwoot's database.
down:
    {{dev}} down --volumes --remove-orphans
    cd ../postgres && just drop chatwoot

# Local dev: follow the logs.
logs:
    {{dev}} logs --follow --tail=100

# Local dev: open a Rails console.
console:
    {{dev}} exec web bundle exec rails console

# Make or update the inboxes in chatwoot/inboxes.tsv, the teams, the Hub's Platform App, and the
# agent bot that the turned-on features need, connected to their inboxes. A file that lists no inbox
# gets none. Writes the tokens into secrets/<env>.env (hub/chatwoot/desk-setup.sh), then sets the
# brand (hub/chatwoot/branding.sh).
# Safe to run again.
setup env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    ../hub/chatwoot/desk-setup.sh {{env}} "$compose"
    ../hub/chatwoot/branding.sh "$compose"

# Print the embed code of a Website inbox's chat widget, with the Lucide message-circle icon on the
# bubble. The website token is read from Chatwoot, from the Website inbox of that name; with no name,
# from the one Website inbox in chatwoot/inboxes.tsv.
widget-snippet env="dev" inbox="":
    ../hub/chatwoot/widget-snippet.sh {{env}} "{{inbox}}"

# Makes one throwaway contact. The public contact routes belong to API inboxes, so the inbox identifier
# is the calls inbox's (Chatwoot > Settings > Inboxes > the inbox > Configuration).
# Prove the public contact routes drop email and phone (Hub Core's hub_public_contact_guard.rb).
check-contact-guard inbox_identifier url="http://localhost:53000":
    #!/usr/bin/env bash
    set -euo pipefail
    contacts="{{url}}/public/api/v1/inboxes/{{inbox_identifier}}/contacts"
    key="contact-guard-check-$(date +%s)"
    fields='{"email":"contact-guard-check@example.com","phone_number":"+13125550100"}'
    created="$(curl --silent --fail-with-body --header 'Content-Type: application/json' \
        --data "$(jq -c --arg key "$key" '. + {source_id: $key}' <<<"$fields")" "$contacts")"
    updated="$(curl --silent --fail-with-body --request PATCH --header 'Content-Type: application/json' \
        --data "$fields" "$contacts/$key")"
    for answer in "$created" "$updated"; do
        if [ "$(jq -r '.email // empty, .phone_number // empty' <<<"$answer")" != "" ]; then
            echo "FAIL: Chatwoot kept an email or phone from the public API: $answer" >&2
            exit 1
        fi
    done
    echo "OK: the public contact routes dropped email and phone."

# A signed-out visit must leave for the login URL (the hub program's /desk/open), and sign-out must
# tell the frame's parent (Hub Core's hub_glue.rb). Run after every version change.
# Prove the hub origin (the ERP) can frame Desk.
check-hub desk_url hub_origin login_url:
    ../hub/chatwoot/check-hub.sh {{desk_url}} {{hub_origin}} {{login_url}}

# Production: first start, or start after prod-down. Needs `just postgres prod-up` first. Pulls the shipped release's image.
prod-up: _edge _db _pull
    {{prod}} up --detach
    just _wait "{{prod}}"

# Production: pull the shipped release's image, migrate, and restart web and worker only. Redis keeps
# running. The old images past image_keep go last, once the new release answers.
prod-update: _edge _db _pull
    {{prod}} up --detach migrate web worker
    just _wait "{{prod}}"
    just _prune-images

# Production: stop everything. Keeps the redis and upload volumes.
prod-down:
    {{prod}} down

# Production: show the containers.
prod-status:
    {{prod}} ps

# Production: follow the logs.
prod-logs:
    {{prod}} logs --follow --tail=100

# Production: open a Rails console.
prod-console:
    {{prod}} exec web bundle exec rails console

# Build the image for local dev, logged in to ghcr.io for Hub Core's Desk files (hub/registry/with-registry.sh).
_build env:
    ../hub/registry/with-registry.sh {{env}} --hub-core-only just _build-script

# The build itself, with no login: `just images-release` is already logged in.
_build-script:
    ../hub/chatwoot/build.sh

# Production: the shared database server must answer first.
_db:
    @docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null || { echo "The database is not running. Start it first: just postgres prod-up" >&2; exit 1; }

# Asks web from inside its container, because production has no port on the host.
_wait compose:
    #!/usr/bin/env bash
    set -euo pipefail
    for _ in $(seq 1 180); do
        if {{compose}} exec -T web wget -q -O /dev/null http://127.0.0.1:3000/api >/dev/null 2>&1; then
            echo "Chatwoot is ready."
            exit 0
        fi
        sleep 1
    done
    echo "Chatwoot never answered. Try the logs recipe." >&2
    exit 1

# The PostgreSQL server's recipes. postgres/justfile imports this file: `just postgres <recipe>`.
#
# Local dev and production use different compose projects, so `down` can never touch the
# production volume. The databases to make are the company's postgres/databases.tsv.
#
# The server is Hub Core's hub-postgres image at the release in .copier-answers.yml (_commit). The
# recipes download it (`_image`) and compose only runs it. Nothing builds it on a server.
#
# A company that needs more in the server (an extension, a tool) adds postgres/Dockerfile, which
# starts FROM ghcr.io/lateef-khan/hub-postgres:${HUB_CORE_VERSION}. Then Postgres is a company image
# like Chatwoot's: CI builds <image_registry>/<stack>-postgres:<release> (hub/just/app-image.just),
# the server pulls it by release, and a laptop builds it on the downloaded hub-postgres.

import '../just/app.just'
import '../just/hub-files.just'
import '../just/app-image.just'

# Each command first writes the superuser password from secrets/<env>.env into .secrets.env.
dev := "../hub/secrets/export.sh dev POSTGRES_SERVER_ .secrets.env && docker compose --project-directory . --file ../hub/postgres/compose.yaml" + override + " --env-file .secrets.env"
prod := "../hub/secrets/export.sh prod POSTGRES_SERVER_ .secrets.env && docker compose --project-directory . --file ../hub/postgres/compose.yaml --file ../hub/postgres/compose.prod.yaml" + override + " --env-file .secrets.env"
psql := "docker exec --interactive \"$STACK_NAME-postgres\" psql --username=postgres --set=ON_ERROR_STOP=1 --quiet"
pgbackrest := "docker exec --user=postgres \"$STACK_NAME-postgres\" pgbackrest"
postgres_repository := "ghcr.io/lateef-khan/hub-postgres"
hub_postgres_image := postgres_repository + ":" + HUB_CORE_VERSION

# true when the company adds its own layer, postgres/Dockerfile. `just images-release` builds the
# image only then.
app_builds := path_exists(module_directory() / "Dockerfile")

# The one image name compose.yaml takes: the company's layer, or Hub Core's image as it is.
export POSTGRES_IMAGE := if app_builds == "true" { HUB_APP_IMAGE } else { hub_postgres_image }

# Local dev: start, wait, and make each app's role and database. An app's `up` runs it first.
up: _db (_image "dev")
    @{{dev}} up --detach --wait --wait-timeout 120
    @just setup dev
    @echo "PostgreSQL is ready."

# Local dev: stop and delete every database.
down:
    {{dev}} down --volumes

# Local dev: delete one app's database. Its role stays. The app's `down` runs it.
drop database:
    #!/usr/bin/env bash
    set -euo pipefail
    if ! docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null; then
        exit 0
    fi
    if [ -n "$(docker ps --quiet --filter "name=^$STACK_NAME-postgres$" --filter "label=com.docker.compose.project=$STACK_NAME-postgres-prod")" ]; then
        echo "$STACK_NAME-postgres is the production server; drop refuses to touch it." >&2
        exit 1
    fi
    docker exec "$STACK_NAME-postgres" dropdb --username=postgres --if-exists --force {{database}}
    echo "Dropped {{database}}."

# Local dev: follow the logs.
logs:
    {{dev}} logs --follow --tail=100

# Production: start, wait, make each app's role and database, and set up backups when S3 is set.
prod-up: _db (_image "prod")
    @{{prod}} $(just _backup-profile) up --detach --wait --wait-timeout 120
    @just _writable
    @just setup prod
    @just _backup-init
    @echo "PostgreSQL is ready."

# Production: download the image of the shipped release and restart on it. A new major version of
# PostgreSQL needs a restore. Then delete the server's older images of it past image_keep, except an
# image a container uses.
prod-update: _db (_image "prod")
    {{prod}} $(just _backup-profile) up --detach --wait --wait-timeout 120
    ../hub/registry/prune-images.sh "${POSTGRES_IMAGE%:*}" "$HUB_IMAGE_KEEP"

# Production: stop. Keeps every database. Stop the apps that use it first.
prod-down:
    {{prod}} --profile backup down

# Production: show the containers.
prod-status:
    {{prod}} --profile backup ps

# Production: follow the logs.
prod-logs:
    {{prod}} --profile backup logs --follow --tail=100

# Open psql as the superuser, on one database.
psql database="postgres":
    docker exec --interactive --tty "$STACK_NAME-postgres" psql --username=postgres --dbname={{database}}

# Each row of postgres/databases.tsv is one app's database: the key of its URL in
# secrets/<env>.env, the URL dev uses when that key is empty, and the extensions to create.
# Make or update each app's role, database, and extensions from its URL in secrets/<env>.env.
setup env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    [ -f databases.tsv ] || { echo "postgres/databases.tsv is missing: one row per app's database." >&2; exit 1; }
    while IFS=$'\t' read -r key dev_url extensions; do
        case "$key" in ''|'#'*) continue ;; esac
        just _app {{env}} "$key" "$dev_url" "$extensions"
    done < databases.tsv

# Production: back up the whole server to S3 now. type is incr, diff, or full.
backup type="incr": _backup-on
    {{pgbackrest}} backup --type={{type}}

# Production: list the backups in S3, with their sizes and times.
backups: _backup-on
    {{pgbackrest}} info

# target is a UTC time such as "2026-09-27 09:30:00+00"; empty means the latest backup and WAL.
# Production: stop every app that uses the server first. Puts back the whole server from S3.
prod-restore target="": _s3-on
    #!/usr/bin/env bash
    set -euo pipefail
    users="$(docker ps --filter "network=$STACK_NAME-db" --format '{{{{.Names}}' | { grep -vx "$STACK_NAME-postgres" || true; })"
    if [ -n "$users" ]; then
        echo "Stop the apps that use the database first (their prod-down):" $users >&2
        exit 1
    fi
    if [ -n "$(docker ps --quiet --filter "name=^$STACK_NAME-postgres$" --filter "label=com.docker.compose.project=$STACK_NAME-postgres")" ]; then
        echo "The dev server is running here. Stop it first: just postgres down" >&2
        exit 1
    fi
    target=()
    if [ -n "{{target}}" ]; then
        target=(--type=time "--target={{target}}" --target-action=promote)
    fi
    just _db
    just _image prod
    {{prod}} --profile backup down
    {{prod}} run --rm --no-deps --user=postgres --entrypoint=pgbackrest postgres --delta "${target[@]}" restore
    just prod-up

# After a restore, the server answers read-only while it replays WAL from S3. setup must wait.
_writable:
    #!/usr/bin/env bash
    set -euo pipefail
    for i in $(seq 1 3600); do
        if [ "$(docker exec "$STACK_NAME-postgres" psql --username=postgres --tuples-only --no-align --command='SELECT pg_is_in_recovery()')" = "f" ]; then
            exit 0
        fi
        [ "$i" = 1 ] && echo "Waiting for the server to finish replaying WAL..."
        sleep 1
    done
    echo "The server is still replaying WAL after an hour. See: just postgres prod-logs" >&2
    exit 1

# `--profile backup` when S3 is set in secrets/prod.env, which starts the backup container.
_backup-profile:
    @grep -qE '^POSTGRES_SERVER_S3_ENDPOINT=.+' ../secrets/prod.env && echo "--profile backup" || true

# Points archive_command at pgBackRest when S3 is set, and at /bin/true (WAL is recycled) when it
# is not. With S3, creates the repository the first time and proves WAL reaches it. Safe to run again.
_backup-init:
    #!/usr/bin/env bash
    set -euo pipefail
    archive() {
        echo "ALTER SYSTEM SET archive_command = '$1'; SELECT pg_reload_conf();" | {{psql}} >/dev/null
    }
    if ! grep -qE '^POSTGRES_SERVER_S3_ENDPOINT=.+' ../secrets/prod.env; then
        archive "/bin/true"
        echo "Backups are off: POSTGRES_SERVER_S3_ENDPOINT is empty in secrets/prod.env."
        exit 0
    fi
    archive "pgbackrest archive-push %p"
    {{pgbackrest}} stanza-create
    {{pgbackrest}} check
    echo "Backups are on."

# Backups exist only for the production server, and only with S3 set.
_backup-on: _s3-on
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -z "$(docker ps --quiet --filter "name=^$STACK_NAME-postgres$" --filter "label=com.docker.compose.project=$STACK_NAME-postgres-prod")" ]; then
        echo "The production server is not running here. Local dev has no backups." >&2
        exit 1
    fi

_s3-on:
    #!/usr/bin/env bash
    set -euo pipefail
    if ! grep -qE '^POSTGRES_SERVER_S3_ENDPOINT=.+' ../secrets/prod.env; then
        echo "Backups are off: set POSTGRES_SERVER_S3_ENDPOINT and the other POSTGRES_SERVER_S3_* keys in secrets/prod.env, then run just postgres prod-up." >&2
        exit 1
    fi

# The superuser creates the extensions, because an app's own role may not.
_app env key dev_url extensions:
    #!/usr/bin/env bash
    set -euo pipefail
    role="$(just _url {{env}} {{key}} "{{dev_url}}" role)"
    password="$(just _url {{env}} {{key}} "{{dev_url}}" password)"
    database="$(just _url {{env}} {{key}} "{{dev_url}}" database)"
    {{psql}} --set=role="$role" --set=password="$password" --set=database="$database" < ../hub/postgres/setup.sql
    {
        echo "SET client_min_messages = warning;"
        for extension in {{extensions}}; do
            echo "CREATE EXTENSION IF NOT EXISTS \"$extension\";"
        done
    } | {{psql}} --dbname="$database"
    echo "$database: role and database are ready."

# One part of an app's URL in secrets/<env>.env: postgres://<role>:<password>@postgres:5432/<database>
# In dev, an empty URL means dev_url.
_url env key dev_url part:
    #!/usr/bin/env bash
    set -euo pipefail
    url="$(grep -m1 '^{{key}}=' ../secrets/{{env}}.env | cut -d= -f2- || true)"
    if [ -z "$url" ] && [ "{{env}}" = "dev" ]; then
        url="{{dev_url}}"
    fi
    pattern='^postgres(ql)?://([^:@/]+):([^@/]+)@postgres(:5432)?/([^/?]+)$'
    if [[ ! "$url" =~ $pattern ]]; then
        echo "{{key}} in secrets/{{env}}.env must look like postgres://<role>:<password>@postgres:5432/<database>" >&2
        exit 1
    fi
    case "{{part}}" in
        role) echo "${BASH_REMATCH[2]}" ;;
        password) echo "${BASH_REMATCH[3]}" ;;
        database) echo "${BASH_REMATCH[5]}" ;;
    esac

# Get the image compose runs. The server only downloads: the hub-postgres image of the pinned Hub
# Core release, logged in to ghcr.io with Hub Core's key only (hub/registry/with-registry.sh), or the
# release's image of the company's layer (`_pull`), and it refuses HUB_CORE_LOCAL=1. A laptop gets
# hub-postgres the same way, or with HUB_CORE_LOCAL=1 builds it from the Hub Core checkout with no
# login, to try a change to postgres-image/. Then it builds the company's layer on it, if there is one.
_image env:
    #!/usr/bin/env bash
    set -euo pipefail

    if [ "{{env}}" != dev ]; then
        if [ "$HUB_CORE_SOURCE" = local ]; then
            echo "The server never builds hub-postgres: it downloads Hub Core's release. Unset HUB_CORE_LOCAL and run it again." >&2
            exit 1
        fi
        if [ "{{app_builds}}" = true ]; then
            just _pull
        else
            ../hub/registry/with-registry.sh {{env}} --hub-core-only docker pull "{{hub_postgres_image}}"
        fi
        exit 0
    fi

    if [ "$HUB_CORE_SOURCE" = local ]; then
        docker build --provenance=false --sbom=false --tag "{{hub_postgres_image}}" "{{hub_core_root}}/postgres-image"
    else
        ../hub/registry/with-registry.sh {{env}} --hub-core-only docker pull "{{hub_postgres_image}}"
    fi
    if [ "{{app_builds}}" = true ]; then
        just _build-script
    fi

# The build of the company's layer, postgres/Dockerfile, on hub-postgres at the pin. `_image dev`
# and `just images-release` run it after hub-postgres is on the machine.
_build-script:
    ../hub/registry/build-image.sh . --build-arg "HUB_CORE_VERSION=$HUB_CORE_VERSION"

# The network the apps share with the server. No recipe deletes it.
_db:
    @docker network inspect "$STACK_NAME-db" >/dev/null 2>&1 || docker network create "$STACK_NAME-db"

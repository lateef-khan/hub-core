# The ERP's recipes: the ERP, and the front door the Persons sign in to. erpnext/justfile imports
# this file: `just erpnext <recipe>`. It sets `site_apps`, the apps to install on the site:
#
#   site_apps := "erpnext crm payments webshop erpnext_s3_integration hub_erp acme_custom"
#
# Local dev and production use different compose projects, so `down` can never touch the
# production volumes. The image is frappe_docker's with the company's erpnext/apps.json, plus the
# company's erpnext/image/Dockerfile, which takes Hub Core's hub_erp app at the pinned version
# (hub/just/hub-files.just). hub/erpnext/build.sh builds it: on a laptop for local dev, and in CI for
# a release (`just images-release`). The server only pulls the release's image, and compose only runs it
# (hub/just/app-image.just).

import '../just/app.just'
import '../just/app-image.just'
import '../just/hub-files.just'

# The hash of what the base image bakes in: apps.json, FRAPPE_BRANCH, the frappe_docker pin.
export BASE_INPUTS_HASH := `../hub/erpnext/base-inputs-hash.sh apps.json ../hub/erpnext/build.sh`

# Each command first writes this app's settings and secrets from secrets/<env>.env into .secrets.env.
dev := "../hub/secrets/export.sh dev ERPNEXT_ .secrets.env ERPNEXT_HUB_CLIENT_SECRET && docker compose --project-directory . --file ../hub/erpnext/compose.yaml" + override + " --env-file .secrets.env"
prod := "../hub/secrets/export.sh prod ERPNEXT_ .secrets.env ERPNEXT_HUB_CLIENT_SECRET && docker compose --project-directory . --file ../hub/erpnext/compose.yaml --file ../hub/erpnext/compose.prod.yaml" + override + " --env-file .secrets.env"

# The one site. compose.yaml sends every request to it.
site := "erp"

# The first build installs the framework and the apps in apps.json from source (15-30 minutes).
# Local dev: build, start, make the site, and wait.
up: _edge _ask-ai-network (_build "dev")
    {{dev}} up --detach
    just setup dev
    just _wait "{{dev}}"
    echo "The ERP is ready on http://localhost:$(grep -oP '^HOST_PORT=\K.+' .secrets.env || echo 53002)/login. User: Administrator."

# Local dev: stop and delete everything local: the database, the site, and the job queue.
down:
    {{dev}} down --volumes --remove-orphans

# Local dev: follow the logs.
logs:
    {{dev}} logs --follow --tail=100

# Local dev: open a Python console on the site.
console:
    {{dev}} exec backend bench --site {{site}} console

# Then runs hub_erp's site setup (wizard, brand, Hub API user, module access, S3 bucket, the Apps
# screen's list) with the company app's steps (hub/erpnext/site.sh). Safe to run again.
# Make the site the first time and install site_apps on it.
setup env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    ../hub/erpnext/site.sh {{env}} {{site}} "$compose" "{{site_apps}}"

# The old pair stops working at once, so restart each app the agent is in next (`just open-webui setup
# <env>`, `just agno up`): each then sends the new key. Turned-off users and roles stay in the ERP.
# Give one AI agent of agents.yaml or agno/agents/ a new ERP key: setup makes its user a new pair and writes its line.
agent-key-rotate env agent:
    AI_AGENT_ROTATE={{quote(agent)}} just setup {{env}}
    @echo "Next: restart each app the agent is in (just open-webui setup {{env}}; just agno up, or just agno prod-up in prod), so each sends its new key."

# The S3 app copies them to the bucket on its own schedule; this one stays on the server.
# Production: back up the database and the files now.
backup:
    {{prod}} exec backend bench --site {{site}} backup --with-files

# Production: first start, or start after prod-down. Makes the site the first time. Pulls the shipped release's image.
prod-up: _edge _ask-ai-network _pull
    {{prod}} up --detach
    just setup prod
    just _wait "{{prod}}"

# The backup is taken from the running site before migrate changes its schema: an image rollback
# after a schema change needs it (restore it with `just erpnext bench restore`). The old images
# past image_keep go last, once the new release answers.
# Production: pull the shipped release's image, back up the site, migrate it, and restart the app. The database and redis keep running.
prod-update: _edge _ask-ai-network _pull backup
    {{prod}} up --detach configurator migrate backend frontend websocket queue-short queue-long scheduler
    just _wait "{{prod}}"
    just _prune-images

# Production: stop everything. Keeps the database, site and queue volumes.
prod-down:
    {{prod}} down

# Production: show the containers.
prod-status:
    {{prod}} ps --all

# Production: follow the logs.
prod-logs:
    {{prod}} logs --follow --tail=100

# Production: open a Python console on the site.
prod-console:
    {{prod}} exec backend bench --site {{site}} console

# The recipes below run in the backend container of the stack named by ERPNEXT_TARGET: prod (the
# default), or dev for the local stack (`ERPNEXT_TARGET=dev just erpnext bench list-apps`).
target := env("ERPNEXT_TARGET", "prod")
stack := if target == "dev" { dev } else { prod }

# Each argument reaches bench as it was typed, so a quoted one stays one argument.
# Run any bench command on the site: `just erpnext bench list-apps`.
[positional-arguments]
bench +args:
    #!/usr/bin/env bash
    set -euo pipefail
    tty=(); [ -t 0 ] || tty=(-T)
    {{stack}} exec "${tty[@]}" backend bench --site {{site}} "$@"

# Make the ERP the front door (Hub Core's docs/erp-app/run-the-front-door.md): the roles of hub_erp_roles, the
# Person ids, the issuer and host_name at ERPNEXT_HOST_NAME, the OAuth Client for the Hub at
# ERPNEXT_HUB_URL, and the site keys hub_url and desk_url (CHATWOOT_FRONTEND_URL) that show the app tiles.
# Also the OAuth Client for Open WebUI once OPENWEBUI_OAUTH_CLIENT_SECRET is set (at
# OPENWEBUI_PUBLIC_URL; on dev an empty one is http://localhost:<OPENWEBUI_HOST_PORT or 3080>, Open
# WebUI's own default), and the one for the desk program once OPENWEBUI_DESK_PUBLIC_URL and
# OPENWEBUI_DESK_CLIENT_SECRET are set (at OPENWEBUI_DESK_PUBLIC_URL, the address desk sends).
# Reads those keys and ERPNEXT_HUB_CLIENT_SECRET from secrets/<env>.env. The secret reaches the
# container as an environment variable, never on a command line.
front-door-setup:
    #!/usr/bin/env bash
    set -euo pipefail
    file="../secrets/{{target}}.env"
    value() {
        grep -m1 "^$1=" "$file" | cut -d= -f2- || true
    }
    need() {
        [ -n "$(value "$1")" ] || { echo "$1 must be set in secrets/{{target}}.env." >&2; exit 1; }
    }
    need ERPNEXT_HOST_NAME
    need ERPNEXT_HUB_CLIENT_SECRET
    need ERPNEXT_HUB_URL
    need CHATWOOT_FRONTEND_URL
    export FD_ERP_URL FD_CLIENT_SECRET FD_HUB_URL FD_DESK_URL
    FD_ERP_URL="$(value ERPNEXT_HOST_NAME)"
    FD_CLIENT_SECRET="$(value ERPNEXT_HUB_CLIENT_SECRET)"
    FD_HUB_URL="$(value ERPNEXT_HUB_URL)"
    FD_DESK_URL="$(value CHATWOOT_FRONTEND_URL)"
    kwargs="dict(erp_url=E['FD_ERP_URL'], client_secret=E['FD_CLIENT_SECRET'], hub_url=E['FD_HUB_URL'], desk_url=E['FD_DESK_URL'])"
    names=(-e FD_ERP_URL -e FD_CLIENT_SECRET -e FD_HUB_URL -e FD_DESK_URL)
    # Open WebUI's sign-in client once its address and secret are set. On dev an
    # empty address is Open WebUI's local one, so sign-in works there with the login form off.
    open_webui_url="$(value OPENWEBUI_PUBLIC_URL)"
    if [ -z "$open_webui_url" ] && [ "{{target}}" = dev ]; then
        port="$(value OPENWEBUI_HOST_PORT)"
        open_webui_url="http://localhost:${port:-3080}"
    fi
    if [ -n "$open_webui_url" ] && [ -n "$(value OPENWEBUI_OAUTH_CLIENT_SECRET)" ]; then
        export FD_OPEN_WEBUI_URL FD_OPEN_WEBUI_CLIENT_SECRET
        FD_OPEN_WEBUI_URL="$open_webui_url"
        FD_OPEN_WEBUI_CLIENT_SECRET="$(value OPENWEBUI_OAUTH_CLIENT_SECRET)"
        kwargs="${kwargs%)}, open_webui_url=E['FD_OPEN_WEBUI_URL'], open_webui_client_secret=E['FD_OPEN_WEBUI_CLIENT_SECRET'])"
        names+=(-e FD_OPEN_WEBUI_URL -e FD_OPEN_WEBUI_CLIENT_SECRET)
    fi
    # The desk program's sign-in client. Its redirect is the one desk sends,
    # <OPENWEBUI_DESK_PUBLIC_URL>/desk/callback, which is not Chatwoot's address.
    if [ -n "$(value OPENWEBUI_DESK_PUBLIC_URL)" ] && [ -n "$(value OPENWEBUI_DESK_CLIENT_SECRET)" ]; then
        export FD_DESK_PROGRAM_URL FD_DESK_CLIENT_SECRET
        FD_DESK_PROGRAM_URL="$(value OPENWEBUI_DESK_PUBLIC_URL)"
        FD_DESK_CLIENT_SECRET="$(value OPENWEBUI_DESK_CLIENT_SECRET)"
        kwargs="${kwargs%)}, desk_program_url=E['FD_DESK_PROGRAM_URL'], desk_client_secret=E['FD_DESK_CLIENT_SECRET'])"
        names+=(-e FD_DESK_PROGRAM_URL -e FD_DESK_CLIENT_SECRET)
    fi
    # bench evaluates --kwargs as Python; E is the container's environment.
    {{stack}} exec -T "${names[@]}" backend bench --site {{site}} execute \
        hub_erp.front_door.setup.apply --kwargs "(lambda E: $kwargs)(__import__('os').environ)"

# Refused while email-link sign-in is off. Administrator's way in is then `just erpnext bench browse
# --user Administrator`, run on the server.
# Email link is the only way in: password sign-in off, for Administrator too.
lock-passwords:
    {{stack}} exec -T backend bench --site {{site}} execute hub_erp.front_door.passwords.lock_passwords

# Password sign-in on again (the rollback of lock-passwords).
unlock-passwords:
    {{stack}} exec -T backend bench --site {{site}} execute hub_erp.front_door.passwords.unlock_passwords

# Build the images for local dev, logged in to ghcr.io for Hub Core's hub_erp files (hub/registry/with-registry.sh).
_build env:
    ../hub/registry/with-registry.sh {{env}} --hub-core-only just _build-script

# The build itself, with no login: `just images-release` is already logged in.
_build-script:
    ../hub/erpnext/build.sh

# Asks the frontend from inside its container, because production has no port on the host.
_wait compose:
    #!/usr/bin/env bash
    set -euo pipefail
    for _ in $(seq 1 180); do
        if {{compose}} exec -T frontend curl --fail --silent --output /dev/null http://127.0.0.1:8080/api/method/ping; then
            echo "The ERP is ready."
            exit 0
        fi
        sleep 1
    done
    echo "The ERP never answered. Try the logs recipe." >&2
    exit 1

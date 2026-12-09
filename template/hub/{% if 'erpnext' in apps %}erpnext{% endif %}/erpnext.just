import '../just/app.just'
import '../just/app-image.just'
import '../just/hub-files.just'

export BASE_INPUTS_HASH := `../hub/erpnext/base-inputs-hash.sh apps.json ../hub/erpnext/build.sh`

dev := "../hub/secrets/export.sh dev ERPNEXT_ .secrets.env ERPNEXT_HUB_CLIENT_SECRET && docker compose --project-directory . --file ../hub/erpnext/compose.yaml $(../hub/erpnext/profiles.sh)" + override + " --env-file .secrets.env"
prod := "../hub/secrets/export.sh prod ERPNEXT_ .secrets.env ERPNEXT_HUB_CLIENT_SECRET && docker compose --project-directory . --file ../hub/erpnext/compose.yaml --file ../hub/erpnext/compose.prod.yaml $(../hub/erpnext/profiles.sh)" + override + " --env-file .secrets.env"

site := "erp"

up: _edge _ask-ai-network (_build "dev")
    {{dev}} up --detach
    just setup dev
    just _wait "{{dev}}"
    echo "The ERP is ready on http://localhost:$(grep -oP '^HOST_PORT=\K.+' .secrets.env || echo 53002)/login. User: Administrator."

down:
    {{dev}} --profile otel down --volumes --remove-orphans

logs:
    {{dev}} logs --follow --tail=100

console:
    {{dev}} exec backend bench --site {{site}} console

setup env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{env}}" = "prod" ]; then
        compose='{{prod}}'
    else
        compose='{{dev}}'
    fi
    ../hub/erpnext/site.sh {{env}} {{site}} "$compose" "{{site_apps}}"

agent-key-rotate env agent:
    AI_AGENT_ROTATE={{quote(agent)}} just setup {{env}}
    @echo "Next: restart each app the agent is in (just open-webui setup {{env}}; just agno up, or just agno prod-up in prod), so each sends its new key."

backup:
    {{prod}} exec backend bench --site {{site}} backup --with-files

prod-up: _edge _ask-ai-network _pull
    {{prod}} up --detach
    just setup prod
    just _wait "{{prod}}"

prod-update: _edge _ask-ai-network _pull backup
    {{prod}} up --detach configurator migrate backend frontend websocket queue-short queue-long scheduler $(../hub/erpnext/profiles.sh services)
    just _wait "{{prod}}"
    just _prune-images

prod-down:
    {{prod}} --profile otel down

prod-status:
    {{prod}} ps --all

prod-logs:
    {{prod}} logs --follow --tail=100

prod-console:
    {{prod}} exec backend bench --site {{site}} console

target := env("ERPNEXT_TARGET", "prod")
stack := if target == "dev" { dev } else { prod }

[positional-arguments]
bench +args:
    #!/usr/bin/env bash
    set -euo pipefail
    tty=(); [ -t 0 ] || tty=(-T)
    {{stack}} exec "${tty[@]}" backend bench --site {{site}} "$@"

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
    if [ -n "$(value OPENWEBUI_DESK_PUBLIC_URL)" ] && [ -n "$(value OPENWEBUI_DESK_CLIENT_SECRET)" ]; then
        export FD_DESK_PROGRAM_URL FD_DESK_CLIENT_SECRET
        FD_DESK_PROGRAM_URL="$(value OPENWEBUI_DESK_PUBLIC_URL)"
        FD_DESK_CLIENT_SECRET="$(value OPENWEBUI_DESK_CLIENT_SECRET)"
        kwargs="${kwargs%)}, desk_program_url=E['FD_DESK_PROGRAM_URL'], desk_client_secret=E['FD_DESK_CLIENT_SECRET'])"
        names+=(-e FD_DESK_PROGRAM_URL -e FD_DESK_CLIENT_SECRET)
    fi
    {{stack}} exec -T "${names[@]}" backend bench --site {{site}} execute \
        hub_erp.front_door.setup.apply --kwargs "(lambda E: $kwargs)(__import__('os').environ)"

lock-passwords:
    {{stack}} exec -T backend bench --site {{site}} execute hub_erp.front_door.passwords.lock_passwords

unlock-passwords:
    {{stack}} exec -T backend bench --site {{site}} execute hub_erp.front_door.passwords.unlock_passwords

_build env:
    ../hub/registry/with-registry.sh {{env}} --hub-core-only just _build-script

_build-script:
    ../hub/erpnext/build.sh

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

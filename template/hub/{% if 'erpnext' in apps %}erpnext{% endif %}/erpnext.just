import '../just/app.just'
import '../just/app-image.just'
import '../just/hub-files.just'

export BASE_INPUTS_HASH := `../hub/erpnext/base-inputs-hash.sh apps.json ../hub/erpnext/build.sh`

export HUB_ERP_APPS := site_apps
export HUB_AGNO_IMAGE := HUB_IMAGE_REGISTRY + "/" + STACK_NAME + "-erpnext-agno:" + image_tag
agno := path_exists(source_directory() / "agno" / "compose.yaml")
agno_files := if agno == "true" { " --file ../hub/erpnext/agno/compose.yaml" } else { "" }
agno_prod_files := if agno == "true" { " --file ../hub/erpnext/agno/compose.prod.yaml" } else { "" }
agno_env := if agno == "true" { " --env-file .agno.secrets.env" } else { "" }
agno_dev_secrets := if agno == "true" { " && ../hub/secrets/export.sh dev AGNO_ .agno.secrets.env" } else { "" }
agno_prod_secrets := if agno == "true" { " && ../hub/secrets/export.sh prod AGNO_ .agno.secrets.env" } else { "" }
without_agno := if agno == "true" { " --scale agno=0" } else { "" }

dev := "../hub/secrets/export.sh dev ERPNEXT_ .secrets.env ERPNEXT_HUB_CLIENT_SECRET" + agno_dev_secrets + " && docker compose --project-directory . --file ../hub/erpnext/compose.yaml" + agno_files + " $(../hub/erpnext/profiles.sh)" + override + agno_env + " --env-file .secrets.env"
prod := "../hub/secrets/export.sh prod ERPNEXT_ .secrets.env ERPNEXT_HUB_CLIENT_SECRET" + agno_prod_secrets + " && docker compose --project-directory . --file ../hub/erpnext/compose.yaml" + agno_files + " --file ../hub/erpnext/compose.prod.yaml" + agno_prod_files + " $(../hub/erpnext/profiles.sh)" + override + agno_env + " --env-file .secrets.env"

site := "erp"

up: _edge (_build "dev")
    if [ "{{agno}}" = true ]; then cd ../postgres && just up; fi
    {{dev}} up --detach{{without_agno}}
    just setup dev
    just _wait "{{dev}}"
    just _agno dev
    echo "The ERP is ready on http://localhost:$(grep -oP '^HOST_PORT=\K.+' .secrets.env || echo 53002)/login. User: Administrator."

down:
    {{dev}} --profile otel down --volumes --remove-orphans
    if [ "{{agno}}" = true ]; then cd ../postgres && just drop agno; fi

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
    @if [ "{{agno}}" = true ] && [ -n "$({{ if env == "prod" { prod } else { dev } }} ps --quiet agno)" ]; then just _agno {{env}}; fi
    @echo "Next: just open-webui setup {{env}} when the agent is in open-webui/agents.yaml, so it sends its new key."

backup:
    {{prod}} exec backend bench --site {{site}} backup --with-files

prod-up: _edge _pull _pull-agno
    {{prod}} up --detach{{without_agno}}
    just setup prod
    just _wait "{{prod}}"
    just _agno prod

prod-update: _edge _pull _pull-agno backup
    {{prod}} up --detach configurator migrate backend frontend websocket queue-short queue-long scheduler $(../hub/erpnext/profiles.sh services)
    just _wait "{{prod}}"
    just _agno prod
    just _prune-images
    if [ "{{agno}}" = true ]; then ../hub/registry/prune-images.sh "$HUB_IMAGE_REGISTRY/$STACK_NAME-erpnext-agno" "$HUB_IMAGE_KEEP"; fi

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

_pull-agno:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{agno}}" = true ]; then
        ../hub/registry/with-registry.sh prod --company-only docker pull "$HUB_AGNO_IMAGE"
    fi

_agno env:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{agno}}" != true ]; then
        exit 0
    fi
    grep -m1 '^AGNO_JWT_VERIFICATION_KEY=' ../secrets/{{env}}.env | grep -qvE "=([\"']{2})?\$" || { echo "Agno does not start without the ERP's public key AGNO_JWT_VERIFICATION_KEY in secrets/{{env}}.env, which the ERP's setup writes: just erpnext setup {{env}}" >&2; exit 1; }
    if [ "{{env}}" = prod ]; then
        compose='{{prod}}'
        docker exec "$STACK_NAME-postgres" pg_isready --quiet --host=127.0.0.1 2>/dev/null || { echo "Agno keeps its data on the postgres app, which is not running. Start it first: just postgres prod-up" >&2; exit 1; }
    else
        compose='{{dev}}'
        (cd ../postgres && just up)
    fi
    agents="$(bash -c "$compose --profile tools run --rm -T agno-tools python -m app.agent_keys")"
    lines=""
    while read -r agent variable; do
        [ -n "${variable:-}" ] || continue
        line="$(grep -m1 "^$variable=" ../secrets/{{env}}.env || true)"
        value="${line#*=}"
        if [ -z "$value" ] || [ "$value" = '""' ] || [ "$value" = "''" ]; then
            echo "The agent $agent sends its own key $variable, which is not set in secrets/{{env}}.env. List it in hub_erp_agents, then run: just erpnext setup {{env}}" >&2
            exit 1
        fi
        lines+="$line"$'\n'
    done <<<"$agents"
    (umask 077 && printf '%s' "$lines" > .agent-keys.secrets.env)
    bash -c "$compose up --detach --wait --wait-timeout 300 agno"

#!/usr/bin/env bash
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@invalid GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@invalid
commit() { git -C "$1" add -A && git -C "$1" commit --quiet -m "$2"; }
step() { echo "== $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

step "The template as release v0.0.1"
tpl="$work/hub-core"
mkdir "$tpl"
cp -r "$repo/copier.yml" "$repo/template" "$tpl/"
git -C "$tpl" init --quiet
commit "$tpl" "v0.0.1"
git -C "$tpl" tag v0.0.1

step "copier copy"
acme="$work/acme"
mkdir "$acme"
git -C "$acme" init --quiet
copier copy --quiet --defaults --vcs-ref v0.0.1 --data-file "$here/answers.yml" "$tpl" "$acme"
cd "$acme"
grep -q '^_commit: v0.0.1$' .copier-answers.yml || fail "the answers do not pin v0.0.1"

mkdir api
cat > api/justfile <<'EOF'
set allow-duplicate-recipes
import '../hub/just/service.just'
compose := "../hub/secrets/export.sh prod API_ .secrets.env && docker compose --file compose.yaml" + override + " --env-file .secrets.env"
EOF
cat > api/compose.yaml <<'EOF'
name: ${STACK_NAME}-api
services:
  api:
    image: nginx:alpine
    environment:
      TOKEN: ${TOKEN:?API_TOKEN must be set in secrets/prod.env}
    networks: [edge]
networks:
  edge:
    external: true
    name: ${STACK_NAME}-edge
EOF
mkdir worker
cat > worker/justfile <<'EOF'
set allow-duplicate-recipes
import '../hub/just/service.just'
import '../hub/just/app-image.just'
compose := "../hub/secrets/export.sh prod WORKER_ .secrets.env && docker compose --file compose.yaml" + override + " --env-file .secrets.env"

prod-up: _edge _pull
    {{compose}} up --detach --wait --wait-timeout 300

prod-update: _edge _pull
    {{compose}} up --detach --wait --wait-timeout 300
    just _prune-images

_build-script:
    ../hub/registry/build-image.sh .
EOF
printf 'FROM alpine:3.20\n' > worker/Dockerfile
cat > worker/compose.yaml <<'EOF'
name: ${STACK_NAME}-worker
services:
  worker:
    image: ${HUB_APP_IMAGE:?run compose through the app's justfile}
    pull_policy: never
    networks: [edge]
networks:
  edge:
    external: true
    name: ${STACK_NAME}-edge
EOF
printf '\n# The company apps.\nmod api\nmod worker\n' >> justfile
printf '\n# you fill\nAPI_TOKEN=\n' >> secrets/company.example.env
commit "$acme" "copier copy"

step "Every justfile parses and evaluates"
just --list >/dev/null
for module in secrets server postgres chatwoot erpnext open-webui cloudflared monitoring api worker; do
    just --list "$module" >/dev/null || fail "just --list $module"
done
for dir in secrets postgres chatwoot erpnext open-webui cloudflared monitoring api worker; do
    (cd "$dir" && just --evaluate >/dev/null) || fail "just --evaluate in $dir"
done
(cd hub/server && just --justfile server.just --evaluate >/dev/null) || fail "just --evaluate hub/server/server.just"
[ "$(just --evaluate STACK_NAME)" = acme ] || fail "STACK_NAME is not the answer"
[ "$(just --evaluate HUB_IMAGE_REGISTRY)" = ghcr.io/acme ] || fail "HUB_IMAGE_REGISTRY is not the answer"
[ "$(just --evaluate HUB_IMAGE_KEEP)" = 3 ] || fail "HUB_IMAGE_KEEP is not the default 3"

step "Every script passes bash -n and shellcheck"
while IFS= read -r script; do
    bash -n "$script" || fail "bash -n $script"
done < <(git ls-files '*.sh')
git ls-files -z '*.sh' | xargs -0 shellcheck

step "hub-nginx-entrypoint.sh makes the realtime Origin match the visitor's Host"
"$here/socketio-origin-test.sh"

step "just secrets init dev and prod, then tidy"
just secrets init dev >/dev/null
just secrets init prod >/dev/null
for env in dev prod; do
    for key in CHATWOOT_SECRET_KEY_BASE ERPNEXT_ENCRYPTION_KEY ERPNEXT_HUB_CLIENT_SECRET OPENWEBUI_TERMINAL_API_KEY OPENWEBUI_MS365_MAIL_API_KEY; do
        grep -qE "^$key=.+" "secrets/$env.env" || fail "init $env did not generate $key"
    done
    [ "$(stat -c %a "secrets/$env.env")" = 600 ] || fail "secrets/$env.env is not mode 600"
done
grep -qE '^POSTGRES_SERVER_SUPERUSER_PASSWORD=.+' secrets/prod.env || fail "init prod did not generate the Postgres password"
grep -qE '^API_TOKEN=$' secrets/prod.env || fail "init did not take the company's keys"
cp secrets/dev.env "$work/dev.env"
just secrets tidy dev >/dev/null
cmp -s secrets/dev.env "$work/dev.env" || fail "tidy changed a file that init had just written"

step "Every compose file, dev and prod, passes docker compose config"
for key in API_TOKEN CLOUDFLARE_TUNNEL_TOKEN \
    CHATWOOT_FRONTEND_URL CHATWOOT_HUB_ORIGIN CHATWOOT_HUB_LOGIN_URL CHATWOOT_LOGOUT_REDIRECT_LINK \
    CHATWOOT_MAILER_SENDER_EMAIL CHATWOOT_SMTP_ADDRESS CHATWOOT_SMTP_PORT CHATWOOT_SMTP_DOMAIN \
    CHATWOOT_SMTP_ENABLE_STARTTLS_AUTO CHATWOOT_STORAGE_ENDPOINT CHATWOOT_STORAGE_REGION \
    CHATWOOT_STORAGE_BUCKET_NAME CHATWOOT_STORAGE_ACCESS_KEY_ID CHATWOOT_STORAGE_SECRET_ACCESS_KEY; do
    hub/secrets/set.sh prod "$key" sample
done
for env in dev prod; do
    for key in OPENWEBUI_OAUTH_ALLOWED_ROLES OPENWEBUI_OAUTH_ADMIN_ROLES ERPNEXT_HOST_NAME; do
        hub/secrets/set.sh "$env" "$key" sample
    done
done
for key in OPENWEBUI_PUBLIC_URL OPENWEBUI_S3_ENDPOINT_URL OPENWEBUI_S3_REGION_NAME OPENWEBUI_S3_BUCKET_NAME \
    OPENWEBUI_S3_ACCESS_KEY_ID OPENWEBUI_S3_SECRET_ACCESS_KEY; do
    hub/secrets/set.sh prod "$key" sample
done
for app in postgres chatwoot erpnext; do
    printf '\n# The self-test.\n_compose-check:\n    {{dev}} config --quiet\n    {{prod}} config --quiet\n' >> "$app/justfile"
done
printf '\n# The self-test.\n_compose-check:\n    {{dev}} --profile setup --profile terminal --profile ms365-mail config --quiet\n    {{prod}} --profile setup --profile terminal --profile ms365-mail config --quiet\n' >> open-webui/justfile
printf '\n_compose-base:\n    {{dev}} config --quiet open-webui hub-agents\n    {{prod}} config --quiet open-webui hub-agents\n' >> open-webui/justfile
for app in cloudflared api worker monitoring; do
    printf '\n# The self-test.\n_compose-check:\n    {{compose}} config --quiet\n' >> "$app/justfile"
done
printf 'services:\n  web:\n    environment:\n      ACME: "1"\n' >> chatwoot/compose.override.yaml
if just monitoring _compose-check 2>/dev/null; then fail "compose started monitoring with no Grafana Cloud endpoint"; fi
hub/secrets/set.sh prod MONITORING_OTEL_ENDPOINT https://otlp-2.example.test/otlp
hub/secrets/set.sh prod MONITORING_OTEL_USERNAME 654321
hub/secrets/set.sh prod MONITORING_OTEL_PASSWORD monitoring-token
for app in postgres chatwoot erpnext open-webui cloudflared api worker monitoring; do
    just "$app" _compose-check || fail "docker compose config for $app"
done
just open-webui _compose-base || fail "docker compose config for open-webui and hub-agents without the features' keys"
for env in dev prod; do
    for key in OPENWEBUI_SETUP_TOKEN OPENWEBUI_HUB_TOKEN OPENWEBUI_HUB_PASSWORD OPENWEBUI_PHONE_WEBHOOK_SECRET \
        OPENWEBUI_PHONE_FALLBACK_NUMBER OPENWEBUI_DESK_ROLE OPENWEBUI_DESK_PUBLIC_URL \
        OPENAI_API_KEY QDRANT_API_KEY GOTO_CLIENT_ID GOTO_CLIENT_SECRET GOTO_PERSONAL_ACCESS_TOKEN GOTO_ACCOUNT_KEY \
        CHATWOOT_URL CHATWOOT_ACCOUNT_ID CHATWOOT_ADMIN_TOKEN CHATWOOT_BOT_TOKEN CHATWOOT_PLATFORM_TOKEN \
        OPENWEBUI_DESK_ERP_API_KEY OPENWEBUI_DESK_ERP_API_SECRET; do
        hub/secrets/set.sh "$env" "$key" sample
    done
done
just open-webui _compose-check || fail "docker compose config for open-webui with every key"
printf '\n_services:\n    {{prod}} config --services | sort | tr %s " "\n' "'\\n'" >> open-webui/justfile
[ "$(just open-webui _services)" = "hub-agents open-webui " ] || fail "the services with the terminal off: $(just open-webui _services)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_ENABLED true
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_API_KEY ""
[ "$(just open-webui _services)" = "hub-agents open-webui " ] || fail "the terminal is on without a key: $(just open-webui _services)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_API_KEY terminal-sample-key
[ "$(just open-webui _services)" = "hub-agents open-terminal open-webui " ] || fail "the services with the terminal on: $(just open-webui _services)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_ENABLED ""
[ "$(just open-webui _services)" = "hub-agents open-webui " ] || fail "the terminal is on with the switch off: $(just open-webui _services)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_ENABLED true
printf '\n_terminal:\n    {{prod}} --profile setup config --format json | jq -c %s\n' \
    "'.services.\"open-terminal\" | {image, volumes: [.volumes[] | [.type, .source, .target]], networks: (.networks | keys), logging: .logging.options, cap_add, key: .environment.OPEN_TERMINAL_API_KEY}'" >> open-webui/justfile
expected='{"image":"ghcr.io/lateef-khan/hub-terminal:0.0.1","volumes":[["volume","terminal-home","/home/user"]],"networks":["terminal"],"logging":{"max-file":"3","max-size":"10m"},"cap_add":["NET_ADMIN"],"key":"terminal-sample-key"}'
[ "$(just open-webui _terminal)" = "$expected" ] || fail "the terminal's compose settings: $(just open-webui _terminal)"
printf '\n_terminal-links:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'[(.services.\"open-webui\".networks | keys | join(\",\")), .services.setup.environment.OPENWEBUI_SETUP_TERMINAL_KEY, .services.setup.environment.OPENWEBUI_SETUP_TERMINAL_URL] | join(\" \")'" >> open-webui/justfile
[ "$(just open-webui _terminal-links)" = "db,default,edge,mail,terminal terminal-sample-key http://open-terminal:8000" ] \
    || fail "how Open WebUI and setup reach the terminal: $(just open-webui _terminal-links)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_ENABLED ""
[ "$(just open-webui _terminal-links)" = "db,default,edge,mail,terminal  http://open-terminal:8000" ] \
    || fail "setup gets the terminal's key with the switch off: $(just open-webui _terminal-links)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_API_KEY ""
printf '\n_mail-missing:\n    {{prod}} config --quiet\n    @../hub/open-webui/ms365-mail-profile.sh --missing | tr %s " "\n' "'\\n'" >> open-webui/justfile
[ "$(just open-webui _services)" = "hub-agents open-webui " ] || fail "the services with the mail server off: $(just open-webui _services)"
printf '\n_images:\n    {{prod}} --profile setup config --images | sort -u | tr %s " "\n' "'\\n'" >> open-webui/justfile
printf '\n_webui-image:\n    {{prod}} config --images open-webui\n' >> open-webui/justfile
webui_image=$(just open-webui _webui-image)
[ "$(just open-webui _images)" = "ghcr.io/lateef-khan/hub-agents:0.0.1 $webui_image " ] \
    || fail "the images with the mail server off: $(just open-webui _images)"
hub/secrets/set.sh prod OPENWEBUI_MS365_MAIL_API_KEY ""
hub/secrets/set.sh prod OPENWEBUI_MS365_MAIL_ENABLED true
[ "$(just open-webui _services)" = "hub-agents open-webui " ] || fail "the mail server is on without its settings: $(just open-webui _services)"
[ "$(just open-webui _mail-missing)" = "OPENWEBUI_MS365_MAIL_TENANT_ID OPENWEBUI_MS365_MAIL_CLIENT_ID OPENWEBUI_MS365_MAIL_CLIENT_SECRET OPENWEBUI_MS365_MAIL_API_KEY " ] \
    || fail "the mail settings it names as missing: $(just open-webui _mail-missing)"
hub/secrets/set.sh prod OPENWEBUI_MS365_MAIL_TENANT_ID mail-sample-tenant
hub/secrets/set.sh prod OPENWEBUI_MS365_MAIL_CLIENT_SECRET mail-sample-secret
hub/secrets/set.sh prod OPENWEBUI_MS365_MAIL_API_KEY mail-sample-key
[ "$(just open-webui _services)" = "hub-agents open-webui " ] || fail "the mail server is on without the company's own client id: $(just open-webui _services)"
[ "$(just open-webui _mail-missing)" = "OPENWEBUI_MS365_MAIL_CLIENT_ID " ] || fail "the mail settings it names as missing with only the client id empty: $(just open-webui _mail-missing)"
hub/secrets/set.sh prod OPENWEBUI_MS365_MAIL_CLIENT_ID mail-sample-client
[ "$(just open-webui _services)" = "hub-agents ms365-mail open-webui " ] || fail "the services with the mail server on: $(just open-webui _services)"
[ "$(just open-webui _images)" = "ghcr.io/lateef-khan/hub-agents:0.0.1 ghcr.io/lateef-khan/hub-ms365-mail:0.0.1 $webui_image " ] \
    || fail "the images with the mail server on: $(just open-webui _images)"
[ -z "$(just open-webui _mail-missing)" ] || fail "the mail settings it names as missing with all four set: $(just open-webui _mail-missing)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_ENABLED true
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_API_KEY terminal-sample-key
[ "$(just open-webui _services)" = "hub-agents ms365-mail open-terminal open-webui " ] || fail "the services with the terminal and the mail server on: $(just open-webui _services)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_ENABLED ""
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_API_KEY ""
hub/secrets/set.sh prod OPENWEBUI_MS365_MAIL_TOOLS mail-sample-tool,other-sample-tool
printf '\n_mail:\n    {{prod}} config --format json | jq -c %s\n' \
    "'.services.\"ms365-mail\" | {image, networks: (.networks | keys), logging: .logging.options, tenant: .environment.MS365_MCP_TENANT_ID, client: .environment.MS365_MCP_CLIENT_ID, secret: .environment.MS365_MCP_CLIENT_SECRET, key: .environment.SUPERGATEWAY_API_KEY, tools: .environment.HUB_MS365_MAIL_TOOLS}'" >> open-webui/justfile
expected='{"image":"ghcr.io/lateef-khan/hub-ms365-mail:0.0.1","networks":["mail"],"logging":{"max-file":"3","max-size":"10m"},"tenant":"mail-sample-tenant","client":"mail-sample-client","secret":"mail-sample-secret","key":"mail-sample-key","tools":"mail-sample-tool,other-sample-tool"}'
[ "$(just open-webui _mail)" = "$expected" ] || fail "the mail server's compose settings: $(just open-webui _mail)"
printf '\n_mail-network:\n    {{prod}} config --format json | jq -c %s\n' \
    "'[.services | to_entries[] | select(.value.networks | has(\"mail\")) | .key] | sort'" >> open-webui/justfile
[ "$(just open-webui _mail-network)" = '["ms365-mail","open-webui"]' ] || fail "who is on the mail network: $(just open-webui _mail-network)"
hub/secrets/set.sh prod OPENWEBUI_MS365_MAIL_ENABLED ""
[ "$(just open-webui _services)" = "hub-agents open-webui " ] || fail "the mail server is on with the switch off: $(just open-webui _services)"
printf '\n_programs:\n    {{dev}} config --format json | jq -r %s\n' \
    "'.services.\"hub-agents\" | [.environment.CHATWOOT_URL, .environment.OPENWEBUI_HUB_TOKEN, .environment.OPENWEBUI_HUB_INBOX_FILE, ([.volumes[] | select(.target == \"/config/inboxes.tsv\") | .source | endswith(\"/chatwoot/inboxes.tsv\")] | tostring), .environment.GOTO_CLIENT_ID, .environment.OPENWEBUI_DESK_ERP_URL, .environment.OPENWEBUI_DESK_ERP_API_KEY, .environment.CHATWOOT_BOT_TOKEN] | join(\" \")'" >> open-webui/justfile
hub/secrets/set.sh dev CHATWOOT_URL http://localhost:53000
hub/secrets/set.sh dev ERPNEXT_HOST_NAME http://erp.acme.localhost:53002
[ "$(just open-webui _programs)" = "http://chatwoot:3000 sample /config/inboxes.tsv [true] sample http://erp.acme.localhost:53002 sample sample" ] \
    || fail "the programs' settings: $(just open-webui _programs)"
hub/secrets/set.sh dev OPENWEBUI_ERP_INTERNAL_URL http://erpnext:8080
hub/secrets/set.sh dev CHATWOOT_URL https://desk.example.test
[ "$(just open-webui _programs)" = "https://desk.example.test sample /config/inboxes.tsv [true] sample http://erpnext:8080 sample sample" ] \
    || fail "the programs' settings with a public Chatwoot and an internal ERP address: $(just open-webui _programs)"

step "just chatwoot setup makes the company's inboxes, and the bot only for a turned-on feature"
chatwoot_bin="$work/chatwoot-bin"
mkdir -p "$chatwoot_bin"
cat > "$chatwoot_bin/curl" <<'FAKE'
#!/usr/bin/env bash
method=GET body=""
while [ "$#" -gt 1 ]; do
    case "$1" in
        --request) method="$2"; shift ;;
        --data) body="$2"; shift ;;
        --header|--form) shift ;;
    esac
    shift
done
path="${1#"$FAKE_CHATWOOT_URL/api/v1/accounts/1"}"
made="$(grep -c '^POST /inboxes ' "$FAKE_CHATWOOT_LOG" || true)"
printf '%s %s %s\n' "$method" "$path" "$(printf '%s' "$body" | jq -c . 2>/dev/null)" >> "$FAKE_CHATWOOT_LOG"
if [ "$method $path" = "${FAKE_CHATWOOT_REFUSE:-}" ]; then
    printf '{"message":"refused"}'
    exit 22
fi
answer='{}'
case "$method $path" in
    "GET /agent_bots"|"GET /teams") answer='[]' ;;
    "POST /agent_bots") answer='{"id":5}' ;;
    "GET /agent_bots/5") answer='{"id":5,"access_token":"bot-sample-token","bot_config":{}}' ;;
    "GET /inboxes") answer="$FAKE_CHATWOOT_INBOXES" ;;
    "POST /inboxes") answer="{\"id\":$((30 + made))}" ;;
    "GET /inbox_members/"*) answer='{"payload":[{"id":4}]}' ;;
esac
printf '%s' "$answer"
FAKE
cat > "$chatwoot_bin/compose" <<'FAKE'
#!/usr/bin/env bash
cat >/dev/null
echo HUB_PLATFORM_TOKEN=platform-sample-token
FAKE
chmod +x "$chatwoot_bin/curl" "$chatwoot_bin/compose"
chatwoot_log="$work/chatwoot.log"
cp chatwoot/inboxes.tsv "$work/inboxes.tsv"
hub/secrets/set.sh dev CHATWOOT_URL https://desk.example.test
hub/secrets/set.sh dev CHATWOOT_ACCOUNT_ID 1
chatwoot_inboxes='{"payload":[{"id":21,"name":"Phone","channel_type":"Channel::Api"},{"id":23,"name":"Email","channel_type":"Channel::Email"}]}'
company_inboxes="$(printf '%s\n' "# The company's inboxes." "Phone	api	phone" \
    "Website	website	chat guest	https://www.example.com" "WhatsApp	existing	chat guest" "Email	existing	staff")"
run_setup() {
    hub/secrets/set.sh dev OPENWEBUI_PHONE_WEBHOOK_SECRET "$1"
    hub/secrets/set.sh dev OPENWEBUI_CALLS_ENABLED "$2"
    hub/secrets/set.sh dev OPENWEBUI_CHAT_BOT_URL "$3"
    printf '%s\n' "$4" > chatwoot/inboxes.tsv
    : > "$chatwoot_log"
    PATH="$chatwoot_bin:$PATH" FAKE_CHATWOOT_URL=https://desk.example.test FAKE_CHATWOOT_LOG="$chatwoot_log" \
        FAKE_CHATWOOT_INBOXES="$chatwoot_inboxes" \
        hub/chatwoot/desk-setup.sh dev "$chatwoot_bin/compose" 2>"$work/chatwoot.out"
}
setup() {
    run_setup "$@" || fail "desk-setup.sh: $(cat "$work/chatwoot.out")"
    { grep -E '^(POST|PATCH|PUT|DELETE) /(inbox|agent_bots)' "$chatwoot_log" || true; } \
        | sed -E 's/^(POST \/agent_bots|POST \/inboxes\/[0-9]+\/set_agent_bot) .*/\1/' \
        | tr '\n' ';'
}
secret() { grep -m1 "^$1=" secrets/dev.env | cut -d= -f2-; }
[ "$(setup "" "" "" "$(cat "$work/inboxes.tsv")")" = "" ] || fail "setup with the starter inbox file made: $(cat "$chatwoot_log")"
[ "$(secret CHATWOOT_PLATFORM_TOKEN)" = "platform-sample-token" ] \
    || fail "the Platform App token setup wrote: $(secret CHATWOOT_PLATFORM_TOKEN)"
[ "$(setup sample "" "" "$(cat "$work/inboxes.tsv")")" = "POST /agent_bots;" ] \
    || fail "setup with the phone on and no inbox listed made: $(cat "$chatwoot_log")"
grep -q 'no inbox in chatwoot/inboxes.tsv is answered by phone' "$work/chatwoot.out" \
    || fail "setup did not say no inbox is answered by phone: $(cat "$work/chatwoot.out")"
[ "$(secret CHATWOOT_BOT_TOKEN)" = "bot-sample-token" ] || fail "the bot token setup wrote: $(secret CHATWOOT_BOT_TOKEN)"
[ "$(setup "" true http://hub-agents:8801/chat "$company_inboxes")" = "PATCH /inboxes/21 {\"enable_auto_assignment\":false};POST /inboxes {\"name\":\"Website\",\"channel\":{\"type\":\"web_widget\",\"website_url\":\"https://www.example.com\",\"widget_color\":\"#015BB5\"}};PATCH /inboxes/30 {\"out_of_office_message\":\"\",\"enable_auto_assignment\":false,\"channel\":{\"website_url\":\"https://www.example.com\",\"widget_color\":\"#015BB5\"}};POST /inbox_members {\"inbox_id\":30,\"user_ids\":[4]};POST /agent_bots;POST /inboxes/21/set_agent_bot;POST /inboxes/30/set_agent_bot;PATCH /agent_bots/5 {\"outgoing_url\":\"http://hub-agents:8801/chat/chatwoot\"};" ] \
    || fail "setup with the call log and the chats on made: $(cat "$chatwoot_log")"
grep -q "Chatwoot has no inbox named 'WhatsApp' yet" "$work/chatwoot.out" \
    || fail "setup did not name the WhatsApp inbox that is not connected: $(cat "$work/chatwoot.out")"
[ "$(setup sample "" "" "$company_inboxes" | tr ';' '\n' | grep 'agent_bot' | tr '\n' ';')" = "POST /agent_bots;POST /inboxes/21/set_agent_bot;" ] \
    || fail "setup with only the phone on joined the bot to: $(cat "$chatwoot_log")"
run_setup "" "" "" "$(printf '%s\n' "# inboxes" "Website	website	chat	https://www.example.com")" \
    && fail "setup took a chat inbox with no model"
grep -q 'line 2 of chatwoot/inboxes.tsv' "$work/chatwoot.out" \
    || fail "setup did not name the line with no model: $(cat "$work/chatwoot.out")"
grep -q -E '^(POST|PATCH)' "$chatwoot_log" && fail "setup changed Chatwoot before it read the whole inbox file: $(cat "$chatwoot_log")"
FAKE_CHATWOOT_REFUSE="POST /inboxes" run_setup "" "" "" "$company_inboxes" \
    && fail "setup went on after Chatwoot refused to make an inbox: $(cat "$chatwoot_log")"
[ "$(tail -n 1 "$chatwoot_log" | cut -d' ' -f1-2)" = "POST /inboxes" ] \
    || fail "setup called Chatwoot after it refused to make an inbox: $(cat "$chatwoot_log")"
printf '%s\n' "$company_inboxes" > chatwoot/inboxes.tsv
snippet="$(PATH="$chatwoot_bin:$PATH" FAKE_CHATWOOT_URL=https://desk.example.test FAKE_CHATWOOT_LOG="$chatwoot_log" \
    FAKE_CHATWOOT_INBOXES='{"payload":[{"id":30,"name":"Website","channel_type":"Channel::WebWidget","website_token":"site-token"}]}' \
    hub/chatwoot/widget-snippet.sh dev)" || fail "widget-snippet.sh with one Website inbox listed"
grep -q 'websiteToken: "site-token"' <<<"$snippet" || fail "the widget snippet's token: $snippet"
cp "$work/inboxes.tsv" chatwoot/inboxes.tsv
hub/secrets/set.sh dev OPENWEBUI_PHONE_WEBHOOK_SECRET sample
hub/secrets/set.sh dev OPENWEBUI_CALLS_ENABLED ""
hub/secrets/set.sh dev OPENWEBUI_CHAT_BOT_URL ""

printf '\n_worker:\n    {{prod}} config --format json | jq -r %s\n' "'.services.worker.networks | keys | join(\" \")'" >> chatwoot/justfile
[ "$(just chatwoot _worker)" = "db default edge" ] || fail "the Chatwoot worker's networks: $(just chatwoot _worker)"
printf '\n_names:\n    {{prod}} config --format json | jq -r %s\n' \
    "'[.name, .services.postgres.container_name, .services.postgres.image, .services.postgres.pull_policy, .volumes.data.name, .networks.db.name] | join(\" \")'" >> postgres/justfile
printf '\n_backup-image:\n    {{prod}} --profile backup config --format json | jq -r %s\n' "'.services.backup.image'" >> postgres/justfile
printf '\n_names:\n    {{prod}} config --format json | jq -r %s\n' \
    "'[.name, .services.web.image, .services.web.environment.ACME, .networks.edge.name, .networks.db.name] | join(\" \")'" >> chatwoot/justfile
[ "$(just postgres _names)" = "acme-postgres-prod acme-postgres ghcr.io/lateef-khan/hub-postgres:0.0.1 never acme-postgres-prod_data acme-db" ] \
    || fail "the production Postgres names: $(just postgres _names)"
[ "$(just postgres _backup-image)" = "ghcr.io/lateef-khan/hub-postgres:0.0.1" ] || fail "the backup container's image: $(just postgres _backup-image)"
[ "$(just chatwoot _names)" = "acme-chatwoot-prod ghcr.io/acme/acme-chatwoot:local 1 acme-edge acme-db" ] \
    || fail "the production Chatwoot names, with the override: $(just chatwoot _names)"
printf '\n_image:\n    {{prod}} config --format json | jq -r %s\n' \
    "'[.services.configurator.image, .services.backend.image, .services.scheduler.image, .services.backend.pull_policy] | join(\" \")'" >> erpnext/justfile
[ "$(just erpnext _image)" = "ghcr.io/acme/acme-erpnext:local ghcr.io/acme/acme-erpnext:local ghcr.io/acme/acme-erpnext:local never" ] \
    || fail "the ERP image: $(just erpnext _image)"
printf '\n_backend-networks:\n    {{prod}} config --format json | jq -c %s\n' \
    "'[.networks[.services.backend.networks | keys[]].name] | sort'" >> erpnext/justfile
[ "$(just erpnext _backend-networks)" = '["acme-erpnext-prod_agno","acme-erpnext-prod_default"]' ] \
    || fail "the ERP backend's networks: $(just erpnext _backend-networks)"
printf '\n_queue-long-networks:\n    {{prod}} config --format json | jq -c %s\n' \
    "'[.networks[.services[\"queue-long\"].networks | keys[]].name] | sort'" >> erpnext/justfile
[ "$(just erpnext _queue-long-networks)" = '["acme-erpnext-prod_agno","acme-erpnext-prod_default"]' ] \
    || fail "the ERP long queue worker's networks: $(just erpnext _queue-long-networks)"
printf '\n_configurator:\n    {{prod}} config --format json | jq -r %s\n' \
    "'.services.configurator | [.environment.HUB_CHROMIUM_PATH, (.command | join(\" \"))] | join(\"|\")'" >> erpnext/justfile
configurator_line="$(just erpnext _configurator)"
[ "${configurator_line%%|*}" = "/usr/bin/chromium-headless-shell" ] \
    || fail "the configurator's Chromium path: ${configurator_line%%|*}"
configurator_command="${configurator_line#*|}"
configurator_command="${configurator_command//\$\$/\$}"
fake_bin="$work/configurator-bin"
mkdir -p "$fake_bin"
# shellcheck disable=SC2016
printf '#!/usr/bin/env bash\necho "$*" >> "$FAKE_BENCH_LOG"\n' > "$fake_bin/bench"
chmod +x "$fake_bin/bench"
run_configurator() {
    local dir chromium
    dir="$(mktemp -d)"
    mkdir "$dir/apps" "$dir/sites"
    printf '%s' "$2" > "$dir/sites/common_site_config.json"
    chromium="$dir/no-such-program"
    if [ "$1" = yes ]; then
        chromium="$dir/chromium-headless-shell"
        printf '#!/bin/sh\n' > "$chromium"
        chmod +x "$chromium"
    fi
    (cd "$dir" && PATH="$fake_bin:$PATH" FAKE_BENCH_LOG="$dir/bench.log" HUB_CHROMIUM_PATH="$chromium" \
        bash -c "$configurator_command") || fail "the configurator command failed"
    grep -h "${3:-chromium_path}" "$dir/bench.log" | sed "s|$dir|<dir>|" || true
    rm -rf "$dir"
}
[ "$(run_configurator yes '{"db_host":"db"}')" = "set-config -g chromium_path <dir>/chromium-headless-shell" ] \
    || fail "the configurator should set chromium_path when the program is there and the key is empty"
[ -z "$(run_configurator yes '{"chromium_path":"/opt/company/chrome"}')" ] \
    || fail "the configurator changed a chromium_path the company set"
[ -z "$(run_configurator no '{"db_host":"db"}')" ] \
    || fail "the configurator set chromium_path with no Chromium in the image"
[ "$(run_configurator no '{"db_host":"db"}' webserver)" = "$(printf 'set-config -g webserver_host backend\nset-config -gp webserver_port 8000')" ] \
    || fail "the configurator should point webserver_host and webserver_port at the backend"
[ -z "$(run_configurator no '{"webserver_host":"web","webserver_port":9001}' webserver)" ] \
    || fail "the configurator changed a webserver_host and webserver_port the company set"
printf '\n_names:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'[.name, .services.\"open-webui\".environment.STORAGE_PROVIDER, .services.\"open-webui\".image, .services.\"hub-agents\".image] | join(\" \")'" >> open-webui/justfile
[ "$(just open-webui _names)" = "acme-open-webui-prod s3 ghcr.io/lateef-khan/hub-open-webui:0.0.1 ghcr.io/lateef-khan/hub-agents:0.0.1" ] \
    || fail "the production Open WebUI names: $(just open-webui _names)"
printf '\n_defaults:\n    {{dev}} config --format json | jq -r %s\n' \
    "'[.services.\"open-webui\".environment.ENABLE_MEMORY_SYSTEM_CONTEXT, .services.\"open-webui\".environment.BYPASS_EMBEDDING_AND_RETRIEVAL, .services.\"hub-agents\".environment.OPENWEBUI_HUB_PUBLIC_PORT, .services.\"hub-agents\".environment.OPENWEBUI_HUB_PRIVATE_PORT, .services.\"hub-agents\".environment.OPENWEBUI_KB_ALLOWED_HOSTS] | join(\" \")'" >> open-webui/justfile
[ "$(just open-webui _defaults)" = "false true 8800 8801 hub-agents:8801" ] \
    || fail "the Open WebUI defaults and the hub ports: $(just open-webui _defaults)"
printf '\n_cors:\n    {{dev}} config --format json | jq -r %s\n' "'.services.\"open-webui\".environment.CORS_ALLOW_ORIGIN'" >> open-webui/justfile
printf '\n_cors-prod:\n    {{prod}} config --format json | jq -r %s\n' "'.services.\"open-webui\".environment.CORS_ALLOW_ORIGIN'" >> open-webui/justfile
[ "$(just open-webui _cors)" = "http://localhost:3080;http://desk.acme.localhost:53000" ] || fail "the dev CORS origins: $(just open-webui _cors)"
hub/secrets/set.sh prod CHATWOOT_FRONTEND_URL https://desk.example.test
[ "$(just open-webui _cors-prod)" = "sample;https://desk.example.test" ] || fail "the prod CORS origins: $(just open-webui _cors-prod)"
hub/secrets/set.sh prod CHATWOOT_FRONTEND_URL sample
printf '\n_otel:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'[.services.\"open-webui\".environment.ENABLE_OTEL, .services.\"open-webui\".environment.OTEL_EXPORTER_OTLP_ENDPOINT, .services.\"open-webui\".environment.OTEL_METRICS_EXPORTER_OTLP_ENDPOINT, .services.\"hub-agents\".environment.OTEL_EXPORTER_OTLP_ENDPOINT, .services.\"open-webui\".environment.ENABLE_OTEL_METRICS, .services.\"open-webui\".environment.OTEL_PYTHON_FASTAPI_EXCLUDED_URLS] | join(\" \")'" >> open-webui/justfile
hub/secrets/set.sh prod OPENWEBUI_OTEL_ENDPOINT https://otel.example.test/otlp
[ "$(just open-webui _otel)" = "true https://otel.example.test/otlp/v1/traces https://otel.example.test/otlp/v1/metrics https://otel.example.test/otlp false /health,/ws/socket.io,/static,/api/v1/models/model/profile/image" ] \
    || fail "the Open WebUI telemetry settings: $(just open-webui _otel)"
hub/secrets/set.sh prod OPENWEBUI_OTEL_ENDPOINT ""
printf '\n_brand:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'[.services.\"open-webui\".environment.OAUTH_PROVIDER_NAME // \"unset\", .services.\"open-webui\".environment.WEBUI_NAME // \"unset\"] | join(\"|\")'" >> open-webui/justfile
[ "$(just open-webui _brand)" = "Acme|Acme" ] || fail "the Open WebUI brand names: $(just open-webui _brand)"
cp brand/brand.env "$work/brand.env"
sed -i "s|^BRAND_NAME=.*|BRAND_NAME=Joe's #1 \$HOME|" brand/brand.env
[ "$(just open-webui _brand)" = "Joe's #1 \$\$HOME|Joe's #1 \$\$HOME" ] || fail "a tricky brand name: $(just open-webui _brand)"
sed -i 's|^BRAND_NAME=.*|BRAND_NAME=|' brand/brand.env
[ "$(just open-webui _brand)" = "unset|unset" ] || fail "an empty brand name must leave both unset: $(just open-webui _brand)"
sed -i '/^BRAND_NAME=/d' brand/brand.env
[ "$(just open-webui _brand)" = "unset|unset" ] || fail "a missing brand name must leave both unset: $(just open-webui _brand)"
rm brand/brand.env
[ "$(just open-webui _brand)" = "unset|unset" ] || fail "a missing brand.env must leave both unset: $(just open-webui _brand)"
cp "$work/brand.env" brand/brand.env
printf '\n_logo:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'.services.setup.environment.OPENWEBUI_SETUP_LOGO'" >> open-webui/justfile
[ -z "$(just open-webui _logo)" ] || fail "no logo file, yet the picture is set: $(just open-webui _logo)"
mkdir -p brand/logos
: > brand/logos/logo.png
[ "$(just open-webui _logo)" = "/brand/logos/logo.png" ] || fail "the logo path: $(just open-webui _logo)"
rm brand/logos/logo.png
hub/secrets/set.sh prod OPENWEBUI_WEBUI_SECRET_KEY ""
if just open-webui _compose-check 2>/dev/null; then fail "compose started Open WebUI without WEBUI_SECRET_KEY"; fi
hub/secrets/set.sh prod OPENWEBUI_WEBUI_SECRET_KEY sample

step "Server monitoring signs in to Grafana Cloud and loads its dashboard and alerts"
printf '\n_alloy:\n    {{compose}} config --format json | jq -r %s\n' \
    "'.services.alloy.environment | [.OTEL_ENDPOINT, .OTEL_USERNAME, .OTEL_PASSWORD, .STACK_NAME, .SMART_TARGETS] | join(\" \")'" >> monitoring/justfile
printf '\n_services:\n    {{compose}} config --services | sort | tr %s " "\n' "'\\n'" >> monitoring/justfile
[ "$(just monitoring _alloy)" = 'https://otlp-2.example.test/otlp 654321 monitoring-token acme [{"__address__":"127.0.0.1:9633"}]' ] \
    || fail "monitoring with its own sign-in: $(just monitoring _alloy)"
[ "$(just monitoring _services)" = "alloy smart " ] || fail "the monitoring services with SMART on: $(just monitoring _services)"
hub/secrets/set.sh prod MONITORING_SMART false
[ "$(just monitoring _services)" = "alloy " ] || fail "the monitoring services with SMART off: $(just monitoring _services)"
[ "$(just monitoring _alloy)" = 'https://otlp-2.example.test/otlp 654321 monitoring-token acme []' ] \
    || fail "Alloy still reads the SMART exporter with SMART off: $(just monitoring _alloy)"
hub/secrets/set.sh prod MONITORING_SMART ""
printf '\n_listen:\n    {{compose}} config --format json | jq -c %s\n' \
    "'[.services[].command[] | select(test(\"listen\"))] | sort'" >> monitoring/justfile
[ "$(just monitoring _listen)" = '["--server.http.listen-addr=127.0.0.1:12345","--web.listen-address=127.0.0.1:9633"]' ] \
    || fail "the monitoring agents' listen addresses: $(just monitoring _listen)"

step "The ERP's own Alloy takes the stack's traces on the edge network only, and only when it is turned on"
# shellcheck disable=SC2016
{
    printf '\n_otel:\n    {{prod}} config --format json | jq -c %s\n' \
        "'[.networks[.services.otel.networks | keys[]].name, .services.otel.networks.edge.aliases, (.services.otel.ports // []), .services.otel.environment.ERP_AUTH, .services.otel.image]'"
    printf '\n_services:\n    {{prod}} config --services | grep -cx otel || true\n'
    printf '\n_update-services:\n    @../hub/secrets/export.sh prod ERPNEXT_ .secrets.env && echo $(../hub/erpnext/profiles.sh services)\n'
} >> erpnext/justfile
[ "$(just erpnext _services)" = 0 ] || fail "the ERP's Alloy runs while ERPNEXT_OTEL_RECEIVER is not true"
[ -z "$(just erpnext _update-services)" ] || fail "prod-update names the ERP's Alloy while it is off"
hub/secrets/set.sh prod ERPNEXT_OTEL_RECEIVER true
hub/secrets/set.sh prod ERPNEXT_OTEL_AUTH '"token k1:s1"'
[ "$(just erpnext _services)" = 1 ] || fail "the ERP's Alloy is not in the stack with ERPNEXT_OTEL_RECEIVER true"
[ "$(just erpnext _update-services)" = otel ] || fail "prod-update does not name the ERP's Alloy while it is on"
[ "$(just erpnext _otel)" = '["acme-edge",["erp-otlp"],[],"token k1:s1","grafana/alloy:v1.22.0"]' ] \
    || fail "the ERP's Alloy's network, address, ports, sign-in or image: $(just erpnext _otel)"
hub/secrets/set.sh prod ERPNEXT_OTEL_RECEIVER ""
hub/secrets/set.sh prod ERPNEXT_OTEL_AUTH ""

grafana_bin="$work/grafana-bin"
mkdir -p "$grafana_bin"
cat > "$grafana_bin/curl" <<'FAKE'
#!/usr/bin/env bash
method=GET out=/dev/stdout body=""
while [ "$#" -gt 1 ]; do
    case "$1" in
        -X|--request) method="$2"; shift ;;
        -o|--output) out="$2"; shift ;;
        --data-binary) body="$(cat "${2#@}")"; shift ;;
        -H|--header|-w|--write-out) shift ;;
    esac
    shift
done
path="${1#"$FAKE_GRAFANA_URL"}"
printf '%s %s %s\n' "$method" "$path" "$(printf '%s' "$body" | jq -c . 2>/dev/null)" >> "$FAKE_GRAFANA_LOG"
code=200 answer='{}'
case "$method $path" in
    "GET /api/datasources")
        answer='[{"uid":"usage-uid","name":"grafanacloud-usage","type":"prometheus"},{"uid":"prom-uid","name":"grafanacloud-acme-prom","type":"prometheus"},{"uid":"history-uid","name":"grafanacloud-acme-alert-state-history","type":"loki"},{"uid":"logs-uid","name":"grafanacloud-acme-logs","type":"loki"}]' ;;
    "GET /api/folders/hub-core") [ -n "${FAKE_GRAFANA_FOLDER:-}" ] || { code=404 answer='{"message":"folder not found"}'; } ;;
    "GET /api/v1/provisioning/contact-points") answer="${FAKE_GRAFANA_CONTACT_POINTS:-[]}" ;;
esac
printf '%s' "$answer" > "$out"
printf '%s' "$code"
FAKE
chmod +x "$grafana_bin/curl"
grafana_log="$work/grafana.log"
grafana_env=(PATH="$grafana_bin:$PATH" FAKE_GRAFANA_URL=https://acme.grafana.example.test FAKE_GRAFANA_LOG="$grafana_log")
hub/secrets/set.sh prod MONITORING_GRAFANA_URL https://acme.grafana.example.test
hub/secrets/set.sh prod MONITORING_GRAFANA_TOKEN glsa_sample-grafana-token
: > "$grafana_log"
if env "${grafana_env[@]}" just monitoring grafana-load >"$work/grafana.out" 2>&1; then
    fail "grafana-load ran with no alert destination"
fi
{ grep -q MONITORING_ALERT_EMAILS "$work/grafana.out" && grep -q MONITORING_ALERT_GOOGLE_CHAT_URL "$work/grafana.out"; } \
    || fail "grafana-load without a destination does not name the settings: $(cat "$work/grafana.out")"
[ ! -s "$grafana_log" ] || fail "grafana-load called Grafana with no alert destination: $(cat "$grafana_log")"
hub/secrets/set.sh prod MONITORING_ALERT_EMAILS "ops@example.test;it@example.test"
env "${grafana_env[@]}" just monitoring grafana-load >"$work/grafana.out" 2>&1 || fail "grafana-load: $(cat "$work/grafana.out")"
grep -q '^POST /api/folders {"uid":"hub-core","title":"Hub Core"}$' "$grafana_log" || fail "grafana-load did not make the folder: $(cat "$grafana_log")"
grep '^POST /api/v1/provisioning/contact-points ' "$grafana_log" | cut -d' ' -f3- | jq -c '{name, type, settings}' > "$work/contact-points"
[ "$(cat "$work/contact-points")" = '{"name":"Hub Core acme","type":"email","settings":{"addresses":"ops@example.test;it@example.test"}}' ] \
    || fail "the email contact point: $(cat "$work/contact-points")"
rules="$(grep '^PUT /api/v1/provisioning/folder/hub-core/rule-groups/acme ' "$grafana_log" | cut -d' ' -f3-)"
[ -n "$rules" ] || fail "grafana-load did not write the acme rule group: $(cat "$grafana_log")"
[ "$(jq -c '[.rules[].title] | sort' <<<"$rules")" = '["acme: a container is down","acme: a container keeps restarting","acme: a container writes errors","acme: a disk is over 80% full","acme: a drive reports a failed health check","acme: a drive reports media errors","acme: an NVMe drive reports a critical warning","acme: the last database backup is older than 1 day","acme: the server stopped sending"]' ] \
    || fail "the acme alert rules: $(jq -c '[.rules[].title]' <<<"$rules")"
[ "$(jq -c '[.rules[].data[0].datasourceUid] | unique' <<<"$rules")" = '["logs-uid","prom-uid"]' ] \
    || fail "the rules' data sources: $(jq -c '[.rules[].data[0].datasourceUid] | unique' <<<"$rules")"
errors_expr="$(jq -r '.rules[] | select(.title == "acme: a container writes errors") | .data[0].model.expr' <<<"$rules")"
[ "$errors_expr" = 'sum by (service_name) (count_over_time({service_namespace="acme"} != "backup command end: completed successfully" [10m]))' ] \
    || fail "the errors alert does not count every line but the backup's success line: $errors_expr"
jq -e 'all(.rules[]; (.data[0].model.expr | contains("\"acme\"")) and .notification_settings.receiver == "Hub Core acme" and .folderUID == "hub-core" and .ruleGroup == "acme")' <<<"$rules" >/dev/null \
    || fail "a rule that is not the acme stack's, or not sent to its contact point: $rules"
grep '^POST /api/dashboards/db ' "$grafana_log" | cut -d' ' -f3- | jq -e '.folderUid == "hub-core" and .overwrite == true and .dashboard.uid == "hub-core-server"' >/dev/null \
    || fail "grafana-load did not write the dashboard: $(cat "$grafana_log")"
hub/secrets/set.sh prod MONITORING_ALERT_GOOGLE_CHAT_URL "https://chat.googleapis.com/v1/spaces/AAA/messages?key=chat-secret-key"
: > "$grafana_log"
env "${grafana_env[@]}" FAKE_GRAFANA_FOLDER=1 FAKE_GRAFANA_CONTACT_POINTS='[{"uid":"acme-email","name":"Hub Core acme","type":"email"}]' \
    just monitoring grafana-load >"$work/grafana.out" 2>&1 || fail "grafana-load again: $(cat "$work/grafana.out")"
grep '^PUT /api/v1/provisioning/contact-points/acme-email ' "$grafana_log" | cut -d' ' -f3- | jq -e '.type == "email"' >/dev/null \
    || fail "grafana-load did not update the email contact point: $(cat "$grafana_log")"
[ "$(grep '^POST /api/v1/provisioning/contact-points ' "$grafana_log" | cut -d' ' -f3- | jq -c '{name, type, settings}')" \
    = '{"name":"Hub Core acme","type":"googlechat","settings":{"url":"https://chat.googleapis.com/v1/spaces/AAA/messages?key=chat-secret-key"}}' ] \
    || fail "the Google Chat contact point: $(cat "$grafana_log")"
! grep -q -e glsa_sample-grafana-token -e chat-secret-key "$work/grafana.out" || fail "grafana-load printed a secret: $(cat "$work/grafana.out")"
emails="$(grep -m1 '^MONITORING_ALERT_EMAILS=' secrets/prod.env | cut -d= -f2-)"
hub/secrets/set.sh prod MONITORING_ALERT_EMAILS ""
: > "$grafana_log"
env "${grafana_env[@]}" FAKE_GRAFANA_FOLDER=1 FAKE_GRAFANA_CONTACT_POINTS='[{"uid":"acme-email","name":"Hub Core acme","type":"email"}]' \
    just monitoring grafana-load >"$work/grafana.out" 2>&1 || fail "grafana-load to chat only: $(cat "$work/grafana.out")"
[ "$(grep -E '^(POST|PUT|DELETE) /api/v1/provisioning/contact-points' "$grafana_log" | cut -d' ' -f1,2 | tr '\n' '|')" \
    = 'POST /api/v1/provisioning/contact-points|DELETE /api/v1/provisioning/contact-points/acme-email|' ] \
    || fail "the contact point calls from email to chat: $(cat "$grafana_log")"
hub/secrets/set.sh prod MONITORING_ALERT_EMAILS "$emails"
hub/secrets/set.sh prod MONITORING_ALERT_GOOGLE_CHAT_URL ""
rm -f -- */.secrets.env

step "just erpnext setup passes every agent key line, keeps those site setup names, and agent-key-rotate writes one agent's new key"
erp_bin="$work/erp-bin" erp_log="$work/erp.log"
mkdir -p "$erp_bin" brand/logos
cat > "$erp_bin/docker" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >> "$FAKE_DOCKER_LOG"
case " $* " in
    *" ps --quiet backend "*) echo backend-id ;;
    *" setup agent-keys ERPNEXT_AGENT_AUTH "*) printf '%s\n' "$FAKE_AGENT_KEYS" ;;
    *" python -m app.agent_keys ERPNEXT_AGENT_AUTH "*) printf '%s\n' "${FAKE_AGNO_AGENT_KEYS:-}" ;;
    *" backend bash -c "*)
        case "${*: -1}" in
            *encryption_key*) echo "$ENCRYPTION_KEY" ;;
            *list-apps*) printf '%s\n' erpnext crm payments webshop erpnext_s3_integration hub_erp ;;
            *site_setup.run.run*)
                echo "rotate=${AI_AGENT_ROTATE:-}" "agents=$(tr '\n' ',' <<<"$AI_AGENTS")" >> "$FAKE_DOCKER_LOG"
                echo "keys=$(grep -oE -- '-e ERPNEXT_AGENT_AUTH[A-Za-z0-9_]*' <<<"$*" | cut -c4- | tr '\n' ',')" >> "$FAKE_DOCKER_LOG"
                echo "agno=${AGNO_URL:-}" >> "$FAKE_DOCKER_LOG"
                printf '%s' "${FAKE_SITE_SETUP:-}" ;;
        esac ;;
esac
FAKE
chmod +x "$erp_bin/docker"
printf 'png' > brand/logos/logo.png
kept='AI_AGENT_KEY mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER'
erp() {
    PATH="$erp_bin:$PATH" FAKE_DOCKER_LOG="$erp_log" FAKE_AGENT_KEYS='mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER' \
        FAKE_SITE_SETUP="${FAKE_SITE_SETUP-$kept}" just erpnext "$@" >> "$work/erp.out" 2>&1 || fail "just erpnext $*: $(cat "$work/erp.out")"
}
hub/secrets/set.sh dev ERPNEXT_AGENT_AUTH_MAIL_DRAFTER '"token m-key:m-secret"'
hub/secrets/set.sh dev ERPNEXT_AGENT_AUTH_OLD_AGENT '"token o-key:o-secret"'
hub/secrets/set.sh dev ERPNEXT_AGENT_AUTHORITY keep
grep -v '^ERPNEXT_AGENT_AUTH_OLD_AGENT=' secrets/dev.env > "$work/dev.env.after-setup"
erp setup dev
cmp -s secrets/dev.env "$work/dev.env.after-setup" \
    || fail "setup must take out the gone agent's line and nothing else: $(diff "$work/dev.env.after-setup" secrets/dev.env)"
grep -qx 'rotate= agents=mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER,' "$erp_log" \
    || fail "a plain setup must ask for no new key, with the agents of agents.yaml: $(cat "$erp_log")"
grep -qx 'keys=ERPNEXT_AGENT_AUTH_MAIL_DRAFTER,ERPNEXT_AGENT_AUTH_OLD_AGENT,' "$erp_log" \
    || fail "site setup must get every agent key line of secrets, and no other line: $(cat "$erp_log")"
: > "$erp_log"
FAKE_SITE_SETUP=$'AI_AGENT_PAIR mail-drafter n-key n-secret\n'"$kept" erp agent-key-rotate dev mail-drafter
grep -q '^rotate=mail-drafter ' "$erp_log" || fail "agent-key-rotate must ask site setup for mail-drafter's new key: $(cat "$erp_log")"
grep -qx 'ERPNEXT_AGENT_AUTH_MAIL_DRAFTER="token n-key:n-secret"' secrets/dev.env || fail "agent-key-rotate did not write the new key"
! grep -q -e 'n-secret' -e 'm-secret' -e 'o-secret' "$work/erp.out" || fail "a key reached the output: $(cat "$work/erp.out")"

: > "$erp_log"
kept=$'AI_AGENT_KEY mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\nAI_AGENT_KEY order-reader ERPNEXT_AGENT_AUTH_ORDER_READER'
FAKE_AGNO_AGENT_KEYS='order-reader ERPNEXT_AGENT_AUTH_ORDER_READER' \
    FAKE_SITE_SETUP=$'AI_AGENT_PAIR order-reader r-key r-secret\n'"$kept" erp setup dev
! grep -q 'app.agent_keys' "$erp_log" || fail "setup must not ask Agno for its agents: $(cat "$erp_log")"
grep -qx 'rotate= agents=mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER,' "$erp_log" \
    || fail "site setup must get only the agents of agents.yaml; it reads hub_erp_agents itself: $(cat "$erp_log")"
[ "$(grep -c '^ERPNEXT_AGENT_AUTH_' secrets/dev.env)" = 2 ] || fail "one key line per agent: $(grep '^ERPNEXT_AGENT_AUTH_' secrets/dev.env)"
grep -qx 'ERPNEXT_AGENT_AUTH_MAIL_DRAFTER="token n-key:n-secret"' secrets/dev.env || fail "the shared agent's key must stay as it is"
grep -qx 'ERPNEXT_AGENT_AUTH_ORDER_READER="token r-key:r-secret"' secrets/dev.env \
    || fail "setup did not write the key of the agent of hub_erp_agents: $(grep '^ERPNEXT_AGENT_AUTH_' secrets/dev.env)"
! grep -q 'r-secret' "$work/erp.out" || fail "a key reached the output: $(cat "$work/erp.out")"

: > "$erp_log"
erp setup dev
grep -qx 'agno=http://agno:7777' "$erp_log" || fail "with the agno app, site setup must get Agno's address: $(cat "$erp_log")"
: > "$erp_log"
FAKE_SITE_SETUP="$kept"$'\nRUN_NOTE_KEY ssh-ed25519 AAAA-site-key' erp setup dev
grep -qx 'AGNO_JWT_VERIFICATION_KEY="ssh-ed25519 AAAA-site-key"' secrets/dev.env || fail "setup did not write the site's run note key for Agno"
grep -q 'wrote the site'"'"'s run note key to AGNO_JWT_VERIFICATION_KEY' "$work/erp.out" || fail "setup did not say it wrote Agno's key"
: > "$work/erp.out"
FAKE_SITE_SETUP="$kept"$'\nRUN_NOTE_KEY ssh-ed25519 AAAA-site-key' erp setup dev
! grep -q 'AGNO_JWT_VERIFICATION_KEY' "$work/erp.out" || fail "setup must not say it wrote a key it already had: $(cat "$work/erp.out")"
for key in ERPNEXT_AGENT_AUTH_MAIL_DRAFTER ERPNEXT_AGENT_AUTH_ORDER_READER ERPNEXT_AGENT_AUTHORITY; do
    hub/secrets/unset.sh dev "$key"
done
hub/secrets/set.sh dev AGNO_JWT_VERIFICATION_KEY ""
rm -f -- brand/logos/logo.png */.secrets.env

step "The image builds run the right docker build, and the registry logins the right logins"
mkdir "$work/bin"
cat > "$work/bin/docker" <<'FAKE'
#!/usr/bin/env bash
line="$*"
if [ "$1" = login ]; then line="$line token=$(cat)"; fi
echo "$line" >> "$FAKE_DOCKER_LOG"
if [ "$1 $2" = "buildx version" ] && [ -n "${FAKE_DOCKER_NO_BUILDX:-}" ]; then exit 1; fi
if [ "$1 $2" = "image inspect" ] && [ -z "${FAKE_DOCKER_HAVE_BASE:-}" ]; then exit 1; fi
if [ "$1 $2 $3" = "buildx imagetools inspect" ]; then
    if [ "$4" = --format ]; then
        printf '{"config":{"Labels":{"hub-core.erpnext-base":"%s"}}}\n' "$(awk -v image="$6" '$1 == image { print $2 }' <<<"${FAKE_DOCKER_LABELS:-}")"
        exit 0
    fi
    case " ${FAKE_DOCKER_IN_REGISTRY:-} " in *" $4 "*) exit 0 ;; esac
    exit 1
fi
if [ "$1 $2" = "image ls" ]; then printf '%s\n' ${FAKE_DOCKER_TAGS:-}; exit 0; fi
if [ "$1 $2" = "ps --all" ]; then printf '%s\n' ${FAKE_DOCKER_IN_USE:-}; exit 0; fi
exit 0
FAKE
chmod +x "$work/bin/docker"
log="$work/docker.log"
fake() { PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" "$@"; }
count() { grep -c -- "$1" "$log" || true; }
line_of() { grep -n -- "$1" "$log" | head -1 | cut -d: -f1; }
logins() { grep -E '^(login|logout)' "$log" | tr '\n' '|'; }
base="ghcr.io/acme/acme-erpnext-frappe:base-$(hub/erpnext/base-inputs-hash.sh erpnext/apps.json | cut -c1-12)"
frappe_branch="$(grep -oP '^FRAPPE_BRANCH="\K[^"]+' hub/erpnext/build.sh)"

: > "$log"
HUB_CORE_LOCAL=1 fake just erpnext _build dev
[ "$(count '^build ')" = 4 ] || fail "a missing base image must give four docker builds, the base, the ERP, Hub Core's Agno and Agno: $(cat "$log")"
grep -qF -- "image inspect $base" "$log" || fail "the base image is not <registry>/<stack>-erpnext-frappe:base-<hash>: $(cat "$log")"
base_build="$(grep -E '^build --no-cache ' "$log")"
for part in "--build-arg FRAPPE_BRANCH=$frappe_branch" '--secret id=apps_json,src=apps.json' "--tag $base"; do
    [[ "$base_build" == *"$part"* ]] || fail "the base build lacks $part: $base_build"
done
app_build="$(grep -E '^build --build-context frappe=' "$log")"
for part in "frappe=docker-image://$base" '--build-arg HUB_CORE_VERSION=0.0.1' '--build-arg HUB_ERP_SOURCE=local' '--tag ghcr.io/acme/acme-erpnext:local image'; do
    [[ "$app_build" == *"$part"* ]] || fail "the app build lacks $part: $app_build"
done
agno_build="$(grep -E '^build --build-context erp=' "$log")"
for part in '--build-context erp=docker-image://ghcr.io/acme/acme-erpnext:local' '--build-arg HUB_CORE_VERSION=0.0.1' \
    '--build-arg HUB_ERP_APPS=erpnext crm payments webshop erpnext_s3_integration hub_erp' \
    '--file agno/Dockerfile --tag ghcr.io/acme/acme-erpnext-agno:local agno'; do
    [[ "$agno_build" == *"$part"* ]] || fail "the Agno build lacks $part: $agno_build"
done
{ [ "$(line_of '^build --build-context frappe=')" -lt "$(line_of '^build --build-context erp=')" ]; } \
    || fail "the Agno image is built after the ERP image it reads: $(cat "$log")"
{ [ "$(line_of '^build --provenance=false --sbom=false --tag ghcr.io/lateef-khan/hub-agno:0.0.1 ')" -lt "$(line_of '^build --build-context erp=')" ]; } \
    || fail "HUB_CORE_LOCAL=1 builds Hub Core's Agno image before the Agno image that starts from it: $(cat "$log")"

: > "$log"
HUB_CORE_LOCAL=1 FAKE_DOCKER_HAVE_BASE=1 fake just erpnext _build dev
[ "$(count '^build ')" = 3 ] || fail "an existing base image must give three docker builds, the ERP, Hub Core's Agno and Agno: $(cat "$log")"

mv erpnext/agno/Dockerfile "$work/agno-dockerfile"
: > "$log"
if output="$(HUB_CORE_LOCAL=1 FAKE_DOCKER_HAVE_BASE=1 fake just erpnext _build dev 2>&1)"; then
    fail "the ERP build of a stack with Agno passed without erpnext/agno/Dockerfile"
fi
[[ "$output" == *"erpnext/agno/Dockerfile is missing"* ]] || fail "the failed build does not name erpnext/agno/Dockerfile: $output"
[ "$(count '^build --build-context erp=')" = 0 ] || fail "the Agno image was built without the company's Dockerfile: $(cat "$log")"
mv "$work/agno-dockerfile" erpnext/agno/Dockerfile

: > "$log"
HUB_CORE_LOCAL=1 fake just chatwoot _build dev
[ "$(count '^build ')" = 1 ] || fail "the Chatwoot build is one docker build: $(cat "$log")"
for part in '--build-context brand=../brand' '--build-arg HUB_CORE_VERSION=0.0.1' '--build-arg HUB_CHATWOOT_SOURCE=local' '--tag ghcr.io/acme/acme-chatwoot:local .'; do
    [[ "$(cat "$log")" == *"$part"* ]] || fail "the Chatwoot build lacks $part: $(cat "$log")"
done
[ -z "$(logins)" ] || fail "HUB_CORE_LOCAL=1 must log in nowhere: $(cat "$log")"

for app in chatwoot erpnext; do
    : > "$log"
    if HUB_CORE_LOCAL=1 FAKE_DOCKER_NO_BUILDX=1 fake just "$app" _build dev 2>/dev/null; then fail "the $app build must stop without buildx"; fi
    [ "$(count '^build ')" = 0 ] || fail "the $app build ran docker build without buildx: $(cat "$log")"
done

hub/secrets/set.sh dev HUB_CORE_PACKAGES_USER hub-user
hub/secrets/set.sh dev HUB_CORE_PACKAGES_TOKEN hub-token
hub/secrets/set.sh dev IMAGES_REGISTRY_USER ci-user
hub/secrets/set.sh dev IMAGES_REGISTRY_TOKEN ci-token
: > "$log"
fake just chatwoot _build dev
[ "$(logins)" = "login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|" ] || fail "the build's logins: $(cat "$log")"
[[ "$(cat "$log")" == *"--build-arg HUB_CHATWOOT_SOURCE=registry"* ]] || fail "the registry build: $(cat "$log")"

: > "$log"
HUB_IMAGE_REGISTRY=ghcr.io/acme fake hub/registry/with-registry.sh dev --company-only true
[ "$(logins)" = "login ghcr.io --username ci-user --password-stdin token=ci-token|logout ghcr.io|" ] \
    || fail "--company-only with a company registry on Hub Core's host: $(cat "$log")"
: > "$log"
HUB_IMAGE_REGISTRY=registry.example.test:5000/acme fake hub/registry/with-registry.sh dev --company-only true
[ "$(logins)" = "login registry.example.test:5000 --username ci-user --password-stdin token=ci-token|logout registry.example.test:5000|" ] \
    || fail "--company-only with a company registry on another host: $(cat "$log")"
: > "$log"
HUB_CORE_LOCAL=1 fake hub/registry/with-registry.sh dev --hub-core-only true
[ -z "$(logins)" ] || fail "HUB_CORE_LOCAL=1 must log in nowhere: $(cat "$log")"
: > "$log"
if fake hub/registry/with-registry.sh dev true 2>/dev/null; then fail "a command that names no host must stop"; fi
[ -z "$(logins)" ] || fail "a command that names no host logged in: $(cat "$log")"
hub/secrets/set.sh dev IMAGES_REGISTRY_TOKEN ""
if HUB_IMAGE_REGISTRY=ghcr.io/acme fake hub/registry/with-registry.sh dev --company-only true 2>/dev/null; then fail "a company user without a token must stop the login"; fi
hub/secrets/set.sh dev IMAGES_REGISTRY_USER ""
hub/secrets/set.sh dev HUB_CORE_PACKAGES_USER ""
hub/secrets/set.sh dev HUB_CORE_PACKAGES_TOKEN ""
if fake hub/registry/with-registry.sh dev --hub-core-only true 2>/dev/null; then fail "a build without Hub Core's token must stop unless HUB_CORE_LOCAL=1"; fi
rm -f -- */.secrets.env

step "The registry login reads the environment when secrets/<env>.env has no key"
: > "$log"
HUB_IMAGE_REGISTRY=ghcr.io/acme IMAGES_REGISTRY_USER=env-user IMAGES_REGISTRY_TOKEN=env-token \
    HUB_CORE_PACKAGES_USER=env-hub-user HUB_CORE_PACKAGES_TOKEN=env-hub-token fake hub/registry/with-registry.sh ci --hub-core-only true
[ "$(logins)" = "login ghcr.io --username env-hub-user --password-stdin token=env-hub-token|logout ghcr.io|" ] \
    || fail "the Hub Core login from the environment: $(cat "$log")"
: > "$log"
HUB_IMAGE_REGISTRY=registry.example.test:5000/acme IMAGES_REGISTRY_USER=env-user IMAGES_REGISTRY_TOKEN=env-token \
    HUB_CORE_PACKAGES_USER=env-hub-user HUB_CORE_PACKAGES_TOKEN=env-hub-token fake hub/registry/with-registry.sh ci --company-only true
[ "$(logins)" = "login registry.example.test:5000 --username env-user --password-stdin token=env-token|logout registry.example.test:5000|" ] \
    || fail "the company login from the environment: $(cat "$log")"

step "The server pulls the release's image and never builds"
[ "$(cd erpnext && just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-erpnext:local ] || fail "a laptop's image is not :local"
[ "$(cd erpnext && HUB_IMAGE_TAG=2026.11.1 just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-erpnext:2026.11.1 ] || fail "HUB_IMAGE_TAG does not name the image"
hub/secrets/set.sh prod IMAGES_REGISTRY_USER server-user
hub/secrets/set.sh prod IMAGES_REGISTRY_TOKEN server-token

for recipe in "erpnext prod-update" "erpnext prod-up" "chatwoot prod-update" "chatwoot prod-up" "worker prod-update" "worker prod-up"; do
    : > "$log"
    # shellcheck disable=SC2086
    if out="$(fake just $recipe 2>&1)"; then fail "just $recipe ran without a RELEASE file"; fi
    [[ "$out" == *"No image for this ref. Cut a release tag."* ]] || fail "just $recipe did not say why: $out"
    { [ "$(count '^pull ')" = 0 ] && [ "$(count '^build ')" = 0 ] && [ "$(count ' up ')" = 0 ]; } || fail "just $recipe touched docker without a RELEASE file: $(cat "$log")"
done

echo 2026.11.1 > RELEASE
[ "$(cd erpnext && just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-erpnext:2026.11.1 ] || fail "the server's image is not the RELEASE file's"
[ "$(cd chatwoot && just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-chatwoot:2026.11.1 ] || fail "the server's Chatwoot image is not the RELEASE file's"

: > "$log"
hub/secrets/set.sh prod AGNO_JWT_VERIFICATION_KEY '"ssh-ed25519 AAAA-site-key"'
FAKE_DOCKER_TAGS="local 2026.9.9 2026.9.10 2026.10.1 2026.11.1 base-abc" FAKE_DOCKER_IN_USE="ghcr.io/acme/acme-erpnext:2026.10.1" fake just erpnext prod-update >/dev/null
[ "$(logins)" = "login ghcr.io --username server-user --password-stdin token=server-token|logout ghcr.io|login ghcr.io --username server-user --password-stdin token=server-token|logout ghcr.io|" ] \
    || fail "the server's pulls must log in to the company's host only: $(cat "$log")"
[ "$(count '^build ')" = 0 ] || fail "prod-update built an image: $(cat "$log")"
pull="$(line_of '^pull ghcr.io/acme/acme-erpnext:2026.11.1$')"
agno_pull="$(line_of '^pull ghcr.io/acme/acme-erpnext-agno:2026.11.1$')"
backup="$(line_of 'bench --site erp backup --with-files')"
migrate="$(line_of 'up --detach configurator migrate')"
agno_up="$(line_of 'up --detach --wait --wait-timeout 300 agno$')"
prune="$(line_of '^image ls ghcr.io/acme/acme-erpnext ')"
agno_prune="$(line_of '^image ls ghcr.io/acme/acme-erpnext-agno ')"
{ [ -n "$pull" ] && [ -n "$agno_pull" ] && [ -n "$backup" ] && [ -n "$migrate" ] && [ -n "$agno_up" ] && [ -n "$prune" ] && [ -n "$agno_prune" ] \
    && [ "$pull" -lt "$backup" ] && [ "$agno_pull" -lt "$backup" ] && [ "$backup" -lt "$migrate" ] && [ "$migrate" -lt "$agno_up" ] \
    && [ "$agno_up" -lt "$prune" ] && [ "$agno_up" -lt "$agno_prune" ]; } \
    || fail "prod-update must pull both images, back up, migrate, start Agno, then prune: $(cat "$log")"
{ [ "$(count '^rmi ')" = 2 ] && grep -qxF 'rmi ghcr.io/acme/acme-erpnext:2026.9.9' "$log" && grep -qxF 'rmi ghcr.io/acme/acme-erpnext-agno:2026.9.9' "$log"; } \
    || fail "the server must remove only 2026.9.9 of each image: $(cat "$log")"
hub/secrets/set.sh prod AGNO_JWT_VERIFICATION_KEY ""

: > "$log"
FAKE_DOCKER_TAGS="2026.7.1 2026.8.1 2026.9.1 2026.10.1 2026.11.1" FAKE_DOCKER_IN_USE="ghcr.io/acme/acme-erpnext:2026.8.1" fake hub/registry/prune-images.sh ghcr.io/acme/acme-erpnext 3 >/dev/null
{ [ "$(count '^rmi ')" = 1 ] && grep -qxF 'rmi ghcr.io/acme/acme-erpnext:2026.7.1' "$log"; } || fail "prune must keep an image a container uses: $(cat "$log")"

: > "$log"
fake just chatwoot prod-update >/dev/null
pull="$(line_of '^pull ghcr.io/acme/acme-chatwoot:2026.11.1$')"
migrate="$(line_of 'up --detach migrate web worker')"
prune="$(line_of '^image ls ghcr.io/acme/acme-chatwoot ')"
{ [ -n "$pull" ] && [ -n "$migrate" ] && [ -n "$prune" ] && [ "$pull" -lt "$migrate" ] && [ "$migrate" -lt "$prune" ]; } \
    || fail "the Chatwoot prod-update must pull, migrate, then prune (lines $pull $migrate $prune): $(cat "$log")"
[ "$(count '^build ')" = 0 ] || fail "the Chatwoot prod-update built an image: $(cat "$log")"

[ "$(cd worker && just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-worker:2026.11.1 ] || fail "the server's worker image is not the RELEASE file's"
: > "$log"
fake just worker prod-update >/dev/null
pull="$(line_of '^pull ghcr.io/acme/acme-worker:2026.11.1$')"
start="$(line_of ' up --detach --wait ')"
prune="$(line_of '^image ls ghcr.io/acme/acme-worker ')"
{ [ -n "$pull" ] && [ -n "$start" ] && [ -n "$prune" ] && [ "$pull" -lt "$start" ] && [ "$start" -lt "$prune" ]; } \
    || fail "the worker prod-update must pull, start, then prune (lines $pull $start $prune): $(cat "$log")"
[ "$(count '^build ')" = 0 ] || fail "the worker prod-update built an image: $(cat "$log")"
rm -f RELEASE -- */.secrets.env
hub/secrets/set.sh prod IMAGES_REGISTRY_USER ""
hub/secrets/set.sh prod IMAGES_REGISTRY_TOKEN ""

step "Postgres is Hub Core's image: downloaded at the pin, built only from a Hub Core checkout on a laptop"
export HUB_CORE_PACKAGES_USER=hub-user HUB_CORE_PACKAGES_TOKEN=hub-token IMAGES_REGISTRY_USER=ci-user IMAGES_REGISTRY_TOKEN=ci-token
postgres_image=ghcr.io/lateef-khan/hub-postgres:0.0.1
: > "$log"
fake just postgres _image dev
[ "$(logins)" = "login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|" ] || fail "the Postgres download's logins: $(cat "$log")"
grep -qxF "pull $postgres_image" "$log" || fail "the Postgres image is not pulled at the Hub Core pin: $(cat "$log")"
[ "$(count '^build ')" = 0 ] || fail "a laptop's Postgres download built an image: $(cat "$log")"

: > "$log"
HUB_CORE_LOCAL=1 HUB_CORE_ROOT="$repo" fake just postgres _image dev
grep -qE "^build .*--tag $postgres_image $repo/postgres-image\$" "$log" || fail "HUB_CORE_LOCAL=1 must build postgres-image/ under the same name: $(cat "$log")"
{ [ -z "$(logins)" ] && [ "$(count '^pull ')" = 0 ]; } || fail "HUB_CORE_LOCAL=1 must log in and pull nowhere: $(cat "$log")"

: > "$log"
FAKE_DOCKER_TAGS="0.0.9 0.0.10 0.0.11 0.0.12" fake just postgres prod-update >/dev/null
pull="$(line_of "^pull $postgres_image\$")"
start="$(line_of ' up --detach --wait ')"
prune="$(line_of '^image ls ghcr.io/lateef-khan/hub-postgres ')"
{ [ -n "$pull" ] && [ -n "$start" ] && [ -n "$prune" ] && [ "$pull" -lt "$start" ] && [ "$start" -lt "$prune" ]; } \
    || fail "the Postgres prod-update must pull, start, then prune (lines $pull $start $prune): $(cat "$log")"
[ "$(count '^build ')" = 0 ] || fail "the Postgres prod-update built an image: $(cat "$log")"
[ "$(count '--build')" = 0 ] || fail "the Postgres prod-update passed --build to compose: $(cat "$log")"
{ [ "$(count '^rmi ')" = 1 ] && grep -qxF 'rmi ghcr.io/lateef-khan/hub-postgres:0.0.9' "$log"; } || fail "the server must remove only hub-postgres:0.0.9: $(cat "$log")"
[ "$(logins)" = "login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|" ] || fail "the server's Postgres download's logins: $(cat "$log")"

for recipe in "_image prod" prod-up prod-update; do
    : > "$log"
    # shellcheck disable=SC2086
    if out="$(HUB_CORE_LOCAL=1 HUB_CORE_ROOT="$repo" fake just postgres $recipe 2>&1)"; then fail "just postgres $recipe ran with HUB_CORE_LOCAL=1"; fi
    [[ "$out" == *"The server never builds hub-postgres"* ]] || fail "just postgres $recipe did not say why: $out"
    { [ "$(count '^build ')" = 0 ] && [ "$(count '^pull ')" = 0 ] && [ "$(count ' up ')" = 0 ]; } || fail "just postgres $recipe touched docker with HUB_CORE_LOCAL=1: $(cat "$log")"
done
unset HUB_CORE_PACKAGES_USER HUB_CORE_PACKAGES_TOKEN IMAGES_REGISTRY_USER IMAGES_REGISTRY_TOKEN
rm -f -- */.secrets.env

step "Postgres with the company's layer: built on hub-postgres on a laptop, pulled by release on the server"
# shellcheck disable=SC2016
printf 'ARG HUB_CORE_VERSION\nFROM ghcr.io/lateef-khan/hub-postgres:${HUB_CORE_VERSION}\n' > postgres/Dockerfile
export HUB_CORE_PACKAGES_USER=hub-user HUB_CORE_PACKAGES_TOKEN=hub-token IMAGES_REGISTRY_USER=ci-user IMAGES_REGISTRY_TOKEN=ci-token
[ "$(just postgres _names)" = "acme-postgres-prod acme-postgres ghcr.io/acme/acme-postgres:local never acme-postgres-prod_data acme-db" ] \
    || fail "the production Postgres names with the company's layer: $(just postgres _names)"
[ "$(just postgres _backup-image)" = "ghcr.io/acme/acme-postgres:local" ] || fail "the backup container's image with the company's layer: $(just postgres _backup-image)"

: > "$log"
fake just postgres _image dev
[ "$(logins)" = "login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|" ] || fail "the layer build's logins: $(cat "$log")"
pull="$(line_of '^pull ghcr.io/lateef-khan/hub-postgres:0.0.1$')"
build="$(line_of '^build .*--tag ghcr.io/acme/acme-postgres:local ')"
{ [ -n "$pull" ] && [ -n "$build" ] && [ "$pull" -lt "$build" ]; } || fail "the laptop must pull hub-postgres, then build the layer: $(cat "$log")"
layer_build="$(grep -E '^build .*--tag ghcr.io/acme/acme-postgres:local ' "$log")"
[[ "$layer_build" == *'--build-arg HUB_CORE_VERSION=0.0.1'* && "$layer_build" == *' .' ]] || fail "the layer build must take the pin and the postgres folder: $layer_build"

: > "$log"
if out="$(fake just postgres prod-up 2>&1)"; then fail "just postgres prod-up ran the company's layer without a RELEASE file"; fi
[[ "$out" == *"No image for this ref. Cut a release tag."* ]] || fail "just postgres prod-up did not say why: $out"
{ [ "$(count '^pull ')" = 0 ] && [ "$(count '^build ')" = 0 ] && [ "$(count ' up ')" = 0 ]; } || fail "just postgres prod-up touched docker without a RELEASE file: $(cat "$log")"
echo 2026.11.1 > RELEASE
: > "$log"
FAKE_DOCKER_TAGS="2026.8.1 2026.9.1 2026.10.1 2026.11.1" fake just postgres prod-update >/dev/null
[ "$(logins)" = "login ghcr.io --username ci-user --password-stdin token=ci-token|logout ghcr.io|" ] || fail "the server's layer pull must log in to the company's host only: $(cat "$log")"
pull="$(line_of '^pull ghcr.io/acme/acme-postgres:2026.11.1$')"
start="$(line_of ' up --detach --wait ')"
prune="$(line_of '^image ls ghcr.io/acme/acme-postgres ')"
{ [ -n "$pull" ] && [ -n "$start" ] && [ -n "$prune" ] && [ "$pull" -lt "$start" ] && [ "$start" -lt "$prune" ]; } \
    || fail "the layer's prod-update must pull, start, then prune (lines $pull $start $prune): $(cat "$log")"
[ "$(count '^build ')" = 0 ] || fail "the layer's prod-update built an image: $(cat "$log")"
{ [ "$(count '^rmi ')" = 1 ] && grep -qxF 'rmi ghcr.io/acme/acme-postgres:2026.8.1' "$log"; } || fail "the server must remove only acme-postgres:2026.8.1: $(cat "$log")"
rm -f RELEASE postgres/Dockerfile -- */.secrets.env
unset HUB_CORE_PACKAGES_USER HUB_CORE_PACKAGES_TOKEN IMAGES_REGISTRY_USER IMAGES_REGISTRY_TOKEN

step "just server sync writes RELEASE for a release tag only"
mkdir "$work/server-home"
cat > "$work/bin/ssh" <<'FAKE'
#!/usr/bin/env bash
echo "ssh $*" >> "${FAKE_SSH_LOG:-/dev/null}"
shift
cd "$FAKE_SERVER_HOME" && bash -c "$*"
FAKE
chmod +x "$work/bin/ssh"
git clone --quiet "$acme" "$work/acme-sync"
sync_to_server() { (cd "$work/acme-sync" && PATH="$work/bin:$PATH" FAKE_SERVER_HOME="$work/server-home" just server sync >/dev/null); }
git -C "$work/acme-sync" tag v2026.11.1
sync_to_server
[ "$(cat "$work/server-home/acme/RELEASE")" = 2026.11.1 ] || fail "sync of a release tag must write RELEASE 2026.11.1"
rm -rf "$work/server-home/acme"
(cd "$work/acme-sync" && PATH="$work/bin:$PATH" FAKE_SERVER_HOME="$work/server-home" just server setup >/dev/null)
[ "$(cat "$work/server-home/acme/RELEASE")" = 2026.11.1 ] || fail "setup of a release tag must ship it and write RELEASE 2026.11.1"
git -C "$work/acme-sync" tag -d v2026.11.1 >/dev/null
git -C "$work/acme-sync" tag some-label
before="$(cd "$work/server-home" && find . -type f -exec sha256sum {} + | sort)"
ssh_log="$work/ssh.log"
for recipe in sync setup; do
    : > "$ssh_log"
    if out="$(cd "$work/acme-sync" && PATH="$work/bin:$PATH" FAKE_SSH_LOG="$ssh_log" FAKE_SERVER_HOME="$work/server-home" just server "$recipe" 2>&1)"; then
        fail "just server $recipe shipped a commit that has no release tag"
    fi
    [[ "$out" == *"No image for this ref. Cut a release tag."* ]] || fail "just server $recipe did not say why: $out"
    [ ! -s "$ssh_log" ] || fail "just server $recipe touched the server before it refused: $(cat "$ssh_log")"
done
[ "$(cd "$work/server-home" && find . -type f -exec sha256sum {} + | sort)" = "$before" ] || fail "a refused sync changed the server's files"
[ "$(cat "$work/server-home/acme/RELEASE")" = 2026.11.1 ] || fail "a refused sync changed RELEASE"
: > "$ssh_log"
if (cd "$work/acme-sync" && PATH="$work/bin:$PATH" FAKE_SSH_LOG="$ssh_log" FAKE_SERVER_HOME="$work/server-home" just server deploy api >/dev/null 2>&1); then
    fail "just server deploy shipped a commit that has no release tag"
fi
[ ! -s "$ssh_log" ] || fail "just server deploy touched the server before it refused: $(cat "$ssh_log")"

step "just images-release builds, labels, pushes, and cleans up the registry"
ids_for() { printf '[%s]' "$1"; }
version_json() { printf '{"id":%s,"metadata":{"container":{"tags":%s}}}' "$1" "$2"; }
releases="$(version_json 11 '["2026.5.1"]'),$(version_json 12 '["2026.6.1"]'),$(version_json 13 '["2026.7.1"]'),$(version_json 14 '["2026.8.1"]'),$(version_json 15 '["2026.9.1"]'),$(version_json 16 '["2026.10.1"]'),$(version_json 17 '["2026.11.1"]'),$(version_json 18 '[]')"
current_base="base-$(hub/erpnext/base-inputs-hash.sh erpnext/apps.json | cut -c1-12)"
mkdir "$work/api"
ids_for "$releases" > "$work/api/acme-chatwoot.json"
ids_for "$releases" > "$work/api/acme-erpnext.json"
ids_for "$releases" > "$work/api/acme-erpnext-agno.json"
ids_for "$releases" > "$work/api/acme-worker.json"
ids_for "$(version_json 21 "[\"$current_base\"]"),$(version_json 22 '["base-111111111111"]'),$(version_json 23 '["base-222222222222"]')" > "$work/api/acme-erpnext-frappe.json"
cat > "$work/bin/curl" <<'FAKE'
#!/usr/bin/env bash
echo "curl $*" >> "$FAKE_CURL_LOG"
url="${!#}"
case "$url" in
    */orgs/acme) [ -z "${FAKE_API_USER:-}" ] || exit 22; echo '{}' ;;
    *versions\?*) name="${url%%/versions*}"; cat "$FAKE_API_DIR/${name##*/}.json" ;;
esac
FAKE
chmod +x "$work/bin/curl"
curl_log="$work/curl.log"
release_env=(
    IMAGES_REGISTRY_USER=ci-user IMAGES_REGISTRY_TOKEN=ci-token
    HUB_CORE_PACKAGES_USER=hub-user HUB_CORE_PACKAGES_TOKEN=hub-token
    GITHUB_SHA=0123abc GITHUB_SERVER_URL=https://github.example.test GITHUB_REPOSITORY=acme/acme-stack
    FAKE_CURL_LOG="$curl_log" FAKE_API_DIR="$work/api"
    FAKE_DOCKER_LABELS="ghcr.io/acme/acme-erpnext:2026.11.1 $current_base
ghcr.io/acme/acme-erpnext:2026.10.1 base-111111111111
ghcr.io/acme/acme-erpnext:2026.9.1 base-111111111111
ghcr.io/acme/acme-erpnext:2026.8.1 base-111111111111
ghcr.io/acme/acme-erpnext:2026.7.1 base-111111111111"
)

: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" just images-release v2026.11.1 >/dev/null
[ "$(logins)" = "login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|login ghcr.io --username ci-user --password-stdin token=ci-token|logout ghcr.io|" ] \
    || fail "images-release logins: $(cat "$log")"
chatwoot_pull="$(line_of '^pull ghcr.io/lateef-khan/hub-chatwoot:0.0.1$')"
erp_pull="$(line_of '^pull ghcr.io/lateef-khan/hub-erp:0.0.1$')"
agno_pull="$(line_of '^pull ghcr.io/lateef-khan/hub-agno:0.0.1$')"
company_login="$(line_of '^login ghcr.io --username ci-user ')"
first_build="$(line_of '^build ')"
first_push="$(line_of '^push ')"
{ [ -n "$chatwoot_pull" ] && [ -n "$erp_pull" ] && [ -n "$agno_pull" ] && [ -n "$company_login" ] && [ -n "$first_build" ] && [ -n "$first_push" ] \
    && [ "$chatwoot_pull" -lt "$company_login" ] && [ "$erp_pull" -lt "$company_login" ] && [ "$agno_pull" -lt "$company_login" ] \
    && [ "$company_login" -lt "$first_build" ] && [ "$first_build" -lt "$first_push" ]; } \
    || fail "images-release must pull hub-chatwoot, hub-erp and hub-agno with Hub Core's key, then log in as the company, then build and push: $(cat "$log")"
[ "$(count '^pull ghcr.io/lateef-khan/')" = 3 ] || fail "images-release pulls exactly hub-chatwoot, hub-erp and hub-agno: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/lateef-khan/hub-agno:0.0.1" "$log" || fail "the pulled hub-agno image is not removed from the machine: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/lateef-khan/hub-chatwoot:0.0.1" "$log" || fail "the pulled hub-chatwoot image is not removed from the machine: $(cat "$log")"
[ "$(count '^build ')" = 5 ] || fail "images-release must build Chatwoot, the ERP base, the ERP, Agno and the worker: $(cat "$log")"
chatwoot_build="$(grep -E '^build .*--tag ghcr.io/acme/acme-chatwoot:2026.11.1 ' "$log")"
erpnext_build="$(grep -E '^build .*--tag ghcr.io/acme/acme-erpnext:2026.11.1 ' "$log")"
for part in '--label org.opencontainers.image.version=2026.11.1' '--label org.opencontainers.image.revision=0123abc' \
    '--label org.opencontainers.image.source=https://github.example.test/acme/acme-stack' '--label hub-core.version=0.0.1' '--build-arg HUB_CORE_VERSION=0.0.1' \
    '--provenance=false' '--sbom=false'; do
    [[ "$chatwoot_build" == *"$part"* ]] || fail "the Chatwoot build lacks $part: $chatwoot_build"
    [[ "$erpnext_build" == *"$part"* ]] || fail "the ERP build lacks $part: $erpnext_build"
done
[[ "$erpnext_build" == *"--label hub-core.erpnext-base=$current_base"* ]] || fail "the ERP build does not label its base: $erpnext_build"
agno_build="$(grep -E '^build .*--tag ghcr.io/acme/acme-erpnext-agno:2026.11.1 ' "$log")"
for part in '--label org.opencontainers.image.version=2026.11.1' '--label hub-core.version=0.0.1' \
    '--build-context erp=docker-image://ghcr.io/acme/acme-erpnext:2026.11.1' '--build-arg HUB_CORE_VERSION=0.0.1'; do
    [[ "$agno_build" == *"$part"* ]] || fail "the Agno build lacks $part: $agno_build"
done
worker_build="$(grep -E '^build .*--tag ghcr.io/acme/acme-worker:2026.11.1 ' "$log")"
for part in '--label org.opencontainers.image.version=2026.11.1' '--label org.opencontainers.image.revision=0123abc' \
    '--label org.opencontainers.image.source=https://github.example.test/acme/acme-stack' '--label hub-core.version=0.0.1' \
    '--provenance=false' '--sbom=false' '--tag ghcr.io/acme/acme-worker:2026.11.1 .'; do
    [[ "$worker_build" == *"$part"* ]] || fail "the worker build lacks $part: $worker_build"
done
[[ "$worker_build" != *hub-core.erpnext-base* ]] || fail "the worker image carries the ERP base label: $worker_build"
grep -q 'acme-api' "$log" && fail "images-release touched the stock-image app api: $(cat "$log")"
grep -qE "^build --no-cache --provenance=false --sbom=false .*--tag $base " "$log" || fail "the missing base is not built as one manifest: $(cat "$log")"
base_push="$(line_of "^push $base\$")"
erpnext_push="$(line_of '^push ghcr.io/acme/acme-erpnext:2026.11.1$')"
{ [ -n "$base_push" ] && [ -n "$erpnext_push" ] && [ "$base_push" -lt "$erpnext_push" ]; } || fail "the new base is pushed before the image on it: $(cat "$log")"
grep -qxF 'push ghcr.io/acme/acme-chatwoot:2026.11.1' "$log" || fail "the Chatwoot image is not pushed: $(cat "$log")"
grep -qxF 'push ghcr.io/acme/acme-worker:2026.11.1' "$log" || fail "the worker image is not pushed: $(cat "$log")"
agno_push="$(line_of '^push ghcr.io/acme/acme-erpnext-agno:2026.11.1$')"
{ [ -n "$agno_push" ] && [ "$erpnext_push" -lt "$agno_push" ]; } || fail "the Agno image is pushed after the ERP image: $(cat "$log")"
[ "$(count '^push ')" = 5 ] || fail "images-release pushes exactly Chatwoot, the base, the ERP, Agno and the worker: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/acme/acme-erpnext-agno:2026.11.1" "$log" || fail "the built Agno image is not removed from the machine: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/acme/acme-worker:2026.11.1" "$log" || fail "the built worker image is not removed from the machine: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/acme/acme-chatwoot:2026.11.1" "$log" || fail "the built Chatwoot image is not removed from the machine: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/acme/acme-erpnext:2026.11.1" "$log" || fail "the built ERP image is not removed from the machine: $(cat "$log")"
for id in 11 12; do
    for image in acme-chatwoot acme-erpnext acme-erpnext-agno acme-worker; do
        grep -qF -- "--request DELETE https://api.github.com/orgs/acme/packages/container/$image/versions/$id" "$curl_log" || fail "version $id of $image is not deleted: $(cat "$curl_log")"
    done
done
grep -qF -- '--request DELETE https://api.github.com/orgs/acme/packages/container/acme-erpnext-frappe/versions/23' "$curl_log" || fail "the base no kept image uses is not deleted: $(cat "$curl_log")"
[ "$(grep -c -- '--request DELETE' "$curl_log")" = 9 ] || fail "images-release deletes exactly 9 versions: $(cat "$curl_log")"
grep -qF -- 'Authorization: Bearer ci-token' "$curl_log" || fail "the registry API is called without the token"

: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" FAKE_DOCKER_IN_REGISTRY="ghcr.io/acme/acme-chatwoot:2026.11.1 ghcr.io/acme/acme-erpnext:2026.11.1 ghcr.io/acme/acme-erpnext-agno:2026.11.1 ghcr.io/acme/acme-worker:2026.11.1" just images-release 2026.11.1 >/dev/null
{ [ "$(count '^build ')" = 0 ] && [ "$(count '^push ')" = 0 ]; } || fail "a re-run of a release must change nothing in the registry: $(cat "$log")"

: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" FAKE_API_USER=1 FAKE_DOCKER_HAVE_BASE=1 FAKE_DOCKER_IN_REGISTRY="$base" just images-release 2026.12.1 >/dev/null
grep -qxF "pull $base" "$log" || fail "the base in the registry is not pulled: $(cat "$log")"
{ [ "$(count '^build --no-cache ')" = 0 ] && ! grep -qxF "push $base" "$log"; } || fail "a base in the registry must not be built or pushed again: $(cat "$log")"
{ [ "$(count '^build ')" = 4 ] && [ "$(count '^push ')" = 4 ]; } || fail "a release builds and pushes Chatwoot, the ERP, Agno and the worker: $(cat "$log")"
grep -qF -- 'https://api.github.com/users/acme/packages/container/acme-chatwoot/versions' "$curl_log" || fail "a user's packages are not cleaned through /users: $(cat "$curl_log")"

# shellcheck disable=SC2016
printf 'ARG HUB_CORE_VERSION\nFROM ghcr.io/lateef-khan/hub-postgres:${HUB_CORE_VERSION}\n' > postgres/Dockerfile
ids_for "$releases" > "$work/api/acme-postgres.json"
: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" FAKE_DOCKER_IN_REGISTRY="ghcr.io/acme/acme-chatwoot:2026.11.1 ghcr.io/acme/acme-erpnext:2026.11.1 ghcr.io/acme/acme-erpnext-agno:2026.11.1 ghcr.io/acme/acme-worker:2026.11.1" just images-release 2026.11.1 >/dev/null
pg_pull="$(line_of '^pull ghcr.io/lateef-khan/hub-postgres:0.0.1$')"
company_login="$(line_of '^login ghcr.io --username ci-user ')"
pg_build="$(line_of '^build .*--tag ghcr.io/acme/acme-postgres:2026.11.1 ')"
pg_push="$(line_of '^push ghcr.io/acme/acme-postgres:2026.11.1$')"
{ [ -n "$pg_pull" ] && [ -n "$company_login" ] && [ -n "$pg_build" ] && [ -n "$pg_push" ] \
    && [ "$pg_pull" -lt "$company_login" ] && [ "$company_login" -lt "$pg_build" ] && [ "$pg_build" -lt "$pg_push" ]; } \
    || fail "images-release must pull hub-postgres with Hub Core's key, then log in as the company, then build and push the layer: $(cat "$log")"
grep -qF -- 'login ghcr.io --username hub-user --password-stdin token=hub-token' <(sed -n "1,${pg_pull}p" "$log") || fail "hub-postgres is not pulled with Hub Core's key: $(cat "$log")"
pg_build_line="$(grep -E '^build .*--tag ghcr.io/acme/acme-postgres:2026.11.1 ' "$log")"
for part in '--build-arg HUB_CORE_VERSION=0.0.1' '--label org.opencontainers.image.version=2026.11.1' '--label hub-core.version=0.0.1'; do
    [[ "$pg_build_line" == *"$part"* ]] || fail "the Postgres layer build lacks $part: $pg_build_line"
done
[ "$(count '^build ')" = 1 ] || fail "only the Postgres layer is new, so only it is built: $(cat "$log")"
for id in 11 12; do
    grep -qF -- "--request DELETE https://api.github.com/orgs/acme/packages/container/acme-postgres/versions/$id" "$curl_log" || fail "version $id of acme-postgres is not deleted: $(cat "$curl_log")"
done
rm postgres/Dockerfile

: > "$log"
if env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" just images-release latest 2>/dev/null; then fail "images-release accepted a version that is not dotted numbers"; fi
[ "$(count '^build ')" = 0 ] || fail "images-release built for a bad version: $(cat "$log")"

sed -i 's|^export HUB_IMAGE_REGISTRY := .*|export HUB_IMAGE_REGISTRY := "registry.example.test:5000/acme"|' hub/settings.just
: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" just images-release 2026.11.1 >/dev/null
grep -qxF 'push registry.example.test:5000/acme/acme-chatwoot:2026.11.1' "$log" || fail "the image is not pushed to the company's registry: $(cat "$log")"
[ ! -s "$curl_log" ] || fail "a registry that is not ghcr.io must get no API calls: $(cat "$curl_log")"
git checkout --quiet -- hub/settings.just
rm -f -- */.secrets.env

step "The registry clean-up plan keeps the newest releases by their numbers"
plan="$(jq -c --argjson count 2 --arg managed '^[0-9]+(\.[0-9]+)+$' --argjson keep '["2026.1.1"]' -f hub/registry/stale-versions.jq <<'JSON'
[{"id":1,"metadata":{"container":{"tags":["2026.1.1"]}}},
 {"id":2,"metadata":{"container":{"tags":["2026.10.2","stable"]}}},
 {"id":3,"metadata":{"container":{"tags":[]}}},
 {"id":4,"metadata":{"container":{"tags":["2026.9.10"]}}},
 {"id":5,"metadata":{"container":{"tags":["latest"]}}},
 {"id":6,"metadata":{"container":{"tags":["2026.9.9"]}}}]
JSON
)"
[ "$plan" = '{"delete":[6],"keep":["2026.1.1","2026.10.2","2026.9.10"]}' ] || fail "the clean-up plan: $plan"

step "The ERP base hash changes with apps.json, FRAPPE_BRANCH and the frappe_docker pin only"
hash_dir="$work/hash"
reset_hash() { rm -rf "$hash_dir"; mkdir "$hash_dir"; cp erpnext/apps.json hub/erpnext/build.sh "$hash_dir/"; }
base_hash() { hub/erpnext/base-inputs-hash.sh "$hash_dir/apps.json" "$hash_dir/build.sh"; }
expect_hash() {
    local now; now="$(base_hash)"
    if [ "$1" = same ] && [ "$now" != "$base" ]; then fail "$2 changed the hash"; fi
    if [ "$1" = different ] && [ "$now" = "$base" ]; then fail "$2 did not change the hash"; fi
    reset_hash
}
reset_hash
base="$(base_hash)"
[[ "$base" =~ ^[0-9a-f]{64}$ ]] || fail "not a sha256: $base"
[ "$(cd erpnext && hub_hash="$(../hub/erpnext/base-inputs-hash.sh)" && echo "$hub_hash")" = "$base" ] || fail "the hash differs without its arguments"
sed -i 's/"v16\.[0-9.]*"/"v16.0.0"/' "$hash_dir/apps.json"
expect_hash different "an ERP tag in apps.json"
sed -i 's|crm"|crm2"|' "$hash_dir/apps.json"
expect_hash different "an app url in apps.json"
sed -i 's/^FRAPPE_BRANCH=.*/FRAPPE_BRANCH="v16.0.0"/' "$hash_dir/build.sh"
expect_hash different "FRAPPE_BRANCH"
sed -i 's|\(frappe_docker.git#\)[0-9a-f]*|\10000000000000000000000000000000000000000|' "$hash_dir/build.sh"
expect_hash different "the frappe_docker pin"
sed -i '1a # A comment.' "$hash_dir/build.sh"
sed -i 's/^base=.*/base=other/' "$hash_dir/build.sh"
expect_hash same "a comment and the base image's name in build.sh"

step "The checks pass on a fresh copy"
hub/ci/check-version.sh
hub/ci/check-drift.sh

step "The drift check fails on an edited hub file"
echo "# edited" >> hub/postgres/postgres.just
if hub/ci/check-drift.sh 2>/dev/null; then fail "the drift check passed an edited hub file"; fi
git checkout --quiet -- hub/postgres/postgres.just
touch hub/extra.just
if hub/ci/check-drift.sh 2>/dev/null; then fail "the drift check passed an added hub file"; fi
rm hub/extra.just

step "The company edits its own files"
echo "# Acme's own line." >> justfile
echo "BRAND_TAGLINE=Acme's own key" >> brand/brand.env
echo "# Acme's own team." >> chatwoot/desk-teams.tsv
echo "# Acme's own step." >> .github/workflows/deploy.yml
echo "COPY --from=ghcr.io/acme/acme-models:1 / /srv/agno/models/" >> erpnext/agno/Dockerfile
commit "$acme" "the company's edits"
owned() { git ls-files | grep -v -e '^hub/' -e '^\.copier-answers\.yml$' | sort | xargs sha256sum; }
owned > "$work/owned-before"

step "The template as release v0.0.2: a hub file and a starter file change"
echo "Release v0.0.2." >> "$tpl/template/hub/README.md"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/justfile.jinja"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/brand/brand.env.jinja"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/{% if 'postgres' in apps %}postgres{% endif %}/justfile"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/{% if 'chatwoot' in apps %}chatwoot{% endif %}/compose.override.yaml"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/{% if 'erpnext' in apps %}erpnext{% endif %}/{% if 'agno' in apps %}agno{% endif %}/Dockerfile"
commit "$tpl" "v0.0.2"
git -C "$tpl" tag v0.0.2

step "just hub-core-bump 0.0.2"
just hub-core-bump 0.0.2
commit "$acme" "Hub Core 0.0.2"
grep -q '^Release v0.0.2\.$' hub/README.md || fail "the upgrade did not rewrite hub/README.md"
grep -q '^_commit: v0.0.2$' .copier-answers.yml || fail "the answers do not record v0.0.2"
owned > "$work/owned-after"
diff "$work/owned-before" "$work/owned-after" || fail "the upgrade changed a company-owned file"
hub/ci/check-drift.sh

step "The version check fails when a part takes another version"
cp chatwoot/compose.override.yaml "$work/override"
printf 'services:\n  chatwoot:\n    build:\n      args:\n        HUB_CORE_VERSION: "0.0.1"\n' > chatwoot/compose.override.yaml
if hub/ci/check-version.sh 2>/dev/null; then fail "the version check passed a HUB_CORE_VERSION build arg at another version"; fi
echo 'build: (docker build "--build-arg" "HUB_CORE_VERSION=0.0.1" ".")' >> justfile
cp "$work/override" chatwoot/compose.override.yaml
if hub/ci/check-version.sh 2>/dev/null; then fail "the version check passed a --build-arg HUB_CORE_VERSION at another version"; fi
git checkout --quiet -- justfile
echo 'FROM ghcr.io/lateef-khan/hub-chatwoot:0.0.1 AS pinned' >> chatwoot/Dockerfile
if hub/ci/check-version.sh 2>/dev/null; then fail "the version check passed a hub-chatwoot image at another tag"; fi
git checkout --quiet -- chatwoot/Dockerfile
echo 'FROM ghcr.io/lateef-khan/hub-agno:0.0.1 AS pinned' >> erpnext/agno/Dockerfile
if hub/ci/check-version.sh 2>/dev/null; then fail "the version check passed a hub-agno image at another tag"; fi
git checkout --quiet -- erpnext/agno/Dockerfile

step "Agno is a service of the ERP app: its own image, the ERP's public key, its agents' keys, the inside networks"
if output="$(just erpnext _agno prod 2>&1)"; then fail "Agno started without the ERP's public key"; fi
[[ "$output" == *"AGNO_JWT_VERIFICATION_KEY in secrets/prod.env, which the ERP's setup writes: just erpnext setup prod"* ]] \
    || fail "the refusal does not name AGNO_JWT_VERIFICATION_KEY: $output"
agno_key="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGVycC1zaXRlLXB1YmxpYy1rZXktZm9yLXRoZS10ZXN0"
hub/secrets/set.sh prod AGNO_JWT_VERIFICATION_KEY "\"$agno_key\""
hub/secrets/set.sh prod AGNO_OTEL_ENDPOINT http://erp-otlp:4318
printf '\n_agno-config:\n    {{prod}} config --format json | jq -c %s\n' \
    "'[.name, .services.agno.image, .services.agno.pull_policy, ([.networks[.services.agno.networks | keys[]].name] | sort), (.services.agno.ports // []), .services.agno.logging.options, (.services.agno.environment | [.JWT_VERIFICATION_KEY, .AGNO_DATABASE_URL, .OTEL_EXPORTER_OTLP_ENDPOINT, .OTEL_SERVICE_NAME])]'" >> erpnext/justfile
agno_url="$(grep -m1 '^AGNO_DATABASE_URL=' secrets/prod.env | cut -d= -f2-)"
expected='["acme-erpnext-prod","ghcr.io/acme/acme-erpnext-agno:local","never",["acme-db","acme-edge","acme-erpnext-prod_agno"],[],{"max-file":"3","max-size":"10m"},["'"$agno_key"'","'"$agno_url"'","http://erp-otlp:4318","agno"]]'
[ "$(just erpnext _agno-config)" = "$expected" ] || fail "Agno's production compose settings: $(just erpnext _agno-config)"
grep -qxP 'AGNO_DATABASE_URL\tpostgres://agno:agno@postgres:5432/agno' postgres/databases.tsv \
    || fail "postgres/databases.tsv has no row for Agno: $(cat postgres/databases.tsv)"
agno_bin="$work/agno-bin"
mkdir -p "$agno_bin"
cat > "$agno_bin/docker" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >> "$FAKE_DOCKER_LOG"
case " $* " in
    *" python -m app.agent_keys "*) printf '%s\n' "$FAKE_AGNO_AGENT_KEYS" ;;
esac
FAKE
chmod +x "$agno_bin/docker"
agno_start() { PATH="$agno_bin:$PATH" FAKE_DOCKER_LOG="$work/agno.log" FAKE_AGNO_AGENT_KEYS="$1" just erpnext _agno prod 2>&1; }
hub/secrets/set.sh prod ERPNEXT_AGENT_AUTH_MAIL_DRAFTER '"token m-key:m-secret"'
hub/secrets/set.sh prod ERPNEXT_AGENT_AUTH_OTHER '"token o-key:o-secret"'
if output="$(agno_start $'mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\norder-reader ERPNEXT_AGENT_AUTH_ORDER_READER')"; then
    fail "Agno started without order-reader's ERP key"
fi
[[ "$output" == *"The agent order-reader sends its own key ERPNEXT_AGENT_AUTH_ORDER_READER, which is not set in secrets/prod.env"* ]] \
    || fail "the refusal does not name ERPNEXT_AGENT_AUTH_ORDER_READER: $output"
grep -q ' up ' "$work/agno.log" && fail "Agno started with a key missing: $(cat "$work/agno.log")"
agno_start 'mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER' >/dev/null || fail "Agno with mail-drafter's key"
grep -q -- '--profile tools run --rm -T agno-tools python -m app.agent_keys$' "$work/agno.log" \
    || fail "the agents' keys must come from the Agno image's app.agent_keys: $(cat "$work/agno.log")"
grep -q -- ' up --detach --wait --wait-timeout 300 agno$' "$work/agno.log" || fail "Agno is not started: $(cat "$work/agno.log")"
hub/secrets/set.sh prod AGNO_ERP_MCP_URL http://erp.example.test/api/v2/mcp
printf '\n_agno-agents:\n    {{prod}} --profile tools config --format json | jq -c %s\n' \
    "'[(.services.agno.environment | .ERPNEXT_AGENT_AUTH_MAIL_DRAFTER, .ERPNEXT_AGENT_AUTH_OTHER, .ERP_MCP_URL), .services.\"agno-tools\".network_mode]'" >> erpnext/justfile
expected='["token m-key:m-secret",null,"http://erp.example.test/api/v2/mcp","none"]'
[ "$(just erpnext _agno-agents)" = "$expected" ] || fail "Agno's agents' keys: $(just erpnext _agno-agents)"
for key in ERPNEXT_AGENT_AUTH_MAIL_DRAFTER ERPNEXT_AGENT_AUTH_OTHER; do
    hub/secrets/unset.sh prod "$key"
done
for key in AGNO_ERP_MCP_URL AGNO_JWT_VERIFICATION_KEY AGNO_OTEL_ENDPOINT; do
    hub/secrets/set.sh prod "$key" ""
done
rm -f -- erpnext/.agent-keys.secrets.env */.secrets.env */.agno.secrets.env

step "just agents: new writes an agent or a workflow and its test into the ERP app, test runs them with no network"
just --list agents >/dev/null
app_dir=erpnext/image/acme_custom
if output="$(just agents new acme_custom order-reader 2>&1)"; then fail "just agents new wrote into an app that is not there"; fi
[[ "$output" == *"erpnext/image/acme_custom/acme_custom/ is missing"* ]] || fail "the refusal does not name the app's folder: $output"
mkdir -p "$app_dir/acme_custom"
printf '[project]\nname = "acme_custom"\n' > "$app_dir/pyproject.toml"
if output="$(just agents new acme_custom Order-Reader 2>&1)"; then fail "just agents new took a name with capitals"; fi
if output="$(just agents new acme_custom order-reader team 2>&1)"; then fail "just agents new took the kind team"; fi
output="$(just agents new acme_custom order-reader)"
agent_dir="$app_dir/acme_custom/agents/order_reader"
for file in "$app_dir/acme_custom/agents/__init__.py" "$agent_dir/__init__.py" "$agent_dir/__tests__/test_order_reader.py"; do
    [ -f "$file" ] || fail "just agents new did not write $file"
done
{ grep -qxF 'AGENT = Agent(' "$agent_dir/__init__.py" && grep -qF 'id="order-reader",' "$agent_dir/__init__.py" \
    && grep -qF 'model=company_model(),' "$agent_dir/__init__.py"; } || fail "the new agent: $(cat "$agent_dir/__init__.py")"
{ grep -qF 'from acme_custom.agents.order_reader import AGENT' "$agent_dir/__tests__/test_order_reader.py" \
    && grep -qF 'with fake_model("Done.") as model' "$agent_dir/__tests__/test_order_reader.py"; } \
    || fail "the new agent's test: $(cat "$agent_dir/__tests__/test_order_reader.py")"
[[ "$output" == *'{"name": "order-reader", "module": "acme_custom.agents.order_reader", "kind": "agent"},'* ]] \
    || fail "just agents new does not print the hooks entry: $output"
[[ "$output" == *'addopts = "--ignore-glob=*/agents/*"'* ]] || fail "just agents new does not ask for the pytest setting: $output"
if output="$(just agents new acme_custom order-reader 2>&1)"; then fail "just agents new wrote over an agent"; fi
printf '[tool.pytest.ini_options]\naddopts = "--ignore-glob=*/agents/*"\n' >> "$app_dir/pyproject.toml"
output="$(just agents new acme_custom mail-drafter workflow)"
{ grep -qxF 'WORKFLOW = Workflow(' "$app_dir/acme_custom/agents/mail_drafter/__init__.py" \
    && grep -qF 'id="mail-drafter",' "$app_dir/acme_custom/agents/mail_drafter/__init__.py"; } \
    || fail "the new workflow: $(cat "$app_dir/acme_custom/agents/mail_drafter/__init__.py")"
[[ "$output" == *'"kind": "workflow"},'* ]] || fail "just agents new does not print the workflow's entry: $output"
python3 -m py_compile "$app_dir"/acme_custom/agents/*/__init__.py "$app_dir"/acme_custom/agents/*/__tests__/test_*.py
: > "$work/agents.log"
PATH="$agno_bin:$PATH" FAKE_DOCKER_LOG="$work/agents.log" just agents test acme_custom >/dev/null
agents_run="$(grep '^run ' "$work/agents.log")"
for part in '--rm --network none ' \
    "--volume $PWD/$app_dir/acme_custom/agents:/srv/agno/apps/acme_custom/agents:ro " \
    ' ghcr.io/acme/acme-erpnext-agno:local python -m unittest acme_custom.agents.mail_drafter.__tests__.test_mail_drafter acme_custom.agents.order_reader.__tests__.test_order_reader'; do
    [[ "$agents_run" == *"$part"* ]] || fail "just agents test lacks $part: $agents_run"
done
mkdir -p "$work/agents-bin"
cat > "$work/agents-bin/docker" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >> "$FAKE_DOCKER_LOG"
case " $* " in
    *" -m hub_erp.ai_agents.export "*)
        out="$(mktemp -d)"
        echo '[]' > "$out/agents.json"
        mkdir "$out/apps"
        : > "$out/requirements.txt"
        tar -C "$out" -cf - .
        rm -rf -- "$out"
        ;;
esac
FAKE
chmod +x "$work/agents-bin/docker"
sed -i 's/^site_apps := "\(.*\)"$/site_apps := "\1 acme_custom"/' erpnext/justfile
: > "$work/agents.log"
PATH="$work/agents-bin:$PATH" FAKE_DOCKER_LOG="$work/agents.log" just agents check >/dev/null
git checkout --quiet -- erpnext/justfile
export_run="$(grep -- ' -m hub_erp.ai_agents.export ' "$work/agents.log")"
for part in '--rm --network none ' \
    "--volume $PWD/$app_dir:/home/frappe/frappe-bench/apps/acme_custom:ro ghcr.io/acme/acme-erpnext:local " \
    ' erpnext crm payments webshop erpnext_s3_integration hub_erp acme_custom'; do
    [[ "$export_run" == *"$part"* ]] || fail "the export of just agents check lacks $part: $export_run"
done
check_run="$(grep -- 'app.import_check' "$work/agents.log")"
for part in '--rm --network none ' ':/srv/agno/agents.json:ro ' ':/srv/agno/apps:ro ' \
    " ghcr.io/acme/acme-erpnext-agno:local sh -c python -m app.import_check && python -m app.check"; do
    [[ "$check_run" == *"$part"* ]] || fail "the Agno part of just agents check lacks $part: $check_run"
done
rm -rf -- "$app_dir"

step "just agents: intent-train, intent-eval and intent-model-image take paths from where they run"
mkdir -p intent-data/router intent-data/models/intent
echo '{"text": "where is my order", "label": "order_status"}' > intent-data/examples.jsonl
for file in model.onnx tokenizer.json head.json held_out.jsonl; do
    echo "$file" > "intent-data/models/intent/$file"
done
if output="$(cd intent-data && just agents intent-train missing.jsonl out 2>&1)"; then
    fail "just agents intent-train ran with no examples file"
fi
[[ "$output" == *"missing.jsonl is missing."* ]] || fail "intent-train does not name the missing file: $output"
: > "$work/agents.log"
(cd intent-data && PATH="$work/agents-bin:$PATH" FAKE_DOCKER_LOG="$work/agents.log" \
    just agents intent-train examples.jsonl out 1 >/dev/null)
grep -qxF "build --quiet --tag hub-intent-training:local $PWD/hub/agents/intent-training" "$work/agents.log" \
    || fail "intent-train does not build the training image: $(cat "$work/agents.log")"
train_run="$(grep '^run ' "$work/agents.log")"
for part in '--rm --network none ' "--volume $PWD/intent-data/examples.jsonl:/in/examples.jsonl:ro " \
    "--volume $PWD/intent-data/out:/out " ' hub-intent-training:local /in/examples.jsonl /out --iterations 1'; do
    [[ "$train_run" == *"$part"* ]] || fail "just agents intent-train lacks $part: $train_run"
done
[ -d intent-data/out ] || fail "intent-train did not make its out folder"
: > "$work/agents.log"
PATH="$work/agents-bin:$PATH" FAKE_DOCKER_LOG="$work/agents.log" \
    just agents intent-eval intent-data/router intent-data/models/intent write >/dev/null
eval_run="$(grep '^run ' "$work/agents.log")"
for part in '--rm --network none ' "--volume $PWD/intent-data/router:/in/folder:rw " \
    "--volume $PWD/intent-data/models/intent:/in/model:ro " \
    ' ghcr.io/acme/acme-erpnext-agno:local python -m app.intent_thresholds /in/folder /in/model /in/model/held_out.jsonl --write'; do
    [[ "$eval_run" == *"$part"* ]] || fail "just agents intent-eval lacks $part: $eval_run"
done
: > "$work/agents.log"
output="$(PATH="$work/agents-bin:$PATH" FAKE_DOCKER_LOG="$work/agents.log" \
    just agents intent-model-image intent-data/router intent-data/models ghcr.io/acme/acme-intent-model:1)"
grep -qF -- "--volume $PWD/intent-data/models:/in/models:ro ghcr.io/acme/acme-erpnext-agno:local python -m app.intent_check /in/folder --models /in/models" \
    "$work/agents.log" || fail "intent-model-image does not check the models first: $(cat "$work/agents.log")"
grep -qF -- 'build --quiet --provenance=false --sbom=false --tag ghcr.io/acme/acme-intent-model:1 --file - ' "$work/agents.log" \
    || fail "intent-model-image does not build the image: $(cat "$work/agents.log")"
[[ "$output" == *"Built ghcr.io/acme/acme-intent-model:1: /intent/head.json /intent/model.onnx /intent/tokenizer.json"$'\n'* ]] \
    || fail "intent-model-image does not list the image's files: $output"
rm -rf -- intent-data

step "A stack with only the tunnel and monitoring"
small="$work/small"
mkdir "$small"
git -C "$small" init --quiet
if copier copy --quiet --defaults --vcs-ref v0.0.2 --data stack_name=small --data 'apps=["cloudflared"]' "$tpl" "$small" 2>/dev/null; then
    fail "copier made a stack without an image_registry"
fi
if copier copy --quiet --defaults --vcs-ref v0.0.2 --data stack_name=small --data 'apps=["cloudflared"]' --data image_registry=https://ghcr.io/acme "$tpl" "$small" 2>/dev/null; then
    fail "copier took an image_registry with https://"
fi
copier copy --quiet --defaults --vcs-ref v0.0.2 --data stack_name=small --data 'apps=["cloudflared", "monitoring"]' \
    --data image_registry=registry.example.test:5000/small --data image_keep=5 "$tpl" "$small"
cd "$small"
[ "$(just --evaluate HUB_IMAGE_REGISTRY)" = registry.example.test:5000/small ] || fail "the small stack's HUB_IMAGE_REGISTRY"
[ "$(just --evaluate HUB_IMAGE_KEEP)" = 5 ] || fail "the small stack's HUB_IMAGE_KEEP"
for path in hub/postgres postgres hub/chatwoot chatwoot hub/erpnext erpnext hub/agno agno hub/agents; do
    [ ! -e "$path" ] || fail "the small stack got $path, of an app it did not pick"
done
! grep -q '^CHATWOOT_' hub/secrets/hub.example.env || fail "the small stack's example has Chatwoot's keys"
! grep -q '^AGNO_' hub/secrets/hub.example.env || fail "the small stack's example has Agno's keys"
just --list >/dev/null
just --list cloudflared >/dev/null
just secrets init prod >/dev/null
hub/secrets/set.sh prod MONITORING_GRAFANA_URL https://small.grafana.example.test
hub/secrets/set.sh prod MONITORING_GRAFANA_TOKEN glsa_sample-grafana-token
hub/secrets/set.sh prod MONITORING_ALERT_EMAILS ops@example.test
: > "$grafana_log"
env "${grafana_env[@]}" FAKE_GRAFANA_URL=https://small.grafana.example.test just monitoring grafana-load >"$work/grafana.out" 2>&1 \
    || fail "grafana-load on the small stack: $(cat "$work/grafana.out")"
[ "$(grep '^PUT /api/v1/provisioning/folder/hub-core/rule-groups/small ' "$grafana_log" | cut -d' ' -f3- | jq -c '[.rules[].title] | sort')" \
    = '["small: a container is down","small: a container keeps restarting","small: a container writes errors","small: a disk is over 80% full","small: a drive reports a failed health check","small: a drive reports media errors","small: an NVMe drive reports a critical warning","small: the server stopped sending"]' ] \
    || fail "the small stack's alert rules: $(cat "$grafana_log")"

echo "The ops kit's self-test passed."

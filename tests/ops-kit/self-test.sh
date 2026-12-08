#!/usr/bin/env bash
# The ops kit's self-test (copier.yml and template/). It makes a company repo from the template with
# the sample answers in answers.yml, then checks what came out:
#
#   1. every justfile parses and evaluates (`just --list`, `just --evaluate`);
#   2. every script passes `bash -n` and shellcheck;
#   3. every compose file, dev and prod with the company's override, passes `docker compose config`
#      with sample secrets from `just secrets init`, also before the AI programs' keys are set, and
#      every Docker name carries STACK_NAME; `just chatwoot setup` makes the inboxes of
#      chatwoot/inboxes.tsv (none for the empty starter), and makes the bot only for a turned-on
#      feature, connected to that feature's inboxes (a fake Chatwoot); `just erpnext setup` takes out
#      the key line of an AI agent no longer in agents.yaml and no other line, keeps an agent of both
#      agents.yaml and agno/agents/ as one agent with one key, refuses two ids with one key name across
#      the two, and `just erpnext agent-key-rotate` writes one agent's new key; it connects the Ask AI
#      chat to the agent agno/agents/ names as ASK_AI and writes the site's run note key for Agno (a
#      fake docker);
#   4. the image builds (hub/<app>/build.sh) run the right `docker build`, and the registry logins
#      (hub/registry/with-registry.sh) log in to and out of the right hosts, with a fake docker;
#      `just images-release` builds, labels and pushes a release, for Hub Core's apps and for a
#      company app with an image of its own, and cleans up the registry (a fake docker and curl),
#      the server's prod-update only pulls, backs up and prunes, Postgres is Hub Core's image, and
#      `just server sync` and `setup` refuse a ref that is not a release tag before they touch the
#      server, and write RELEASE for a release tag (a fake ssh);
#   5. the ERP base hash changes with exactly its inputs;
#   6. the drift check passes, and fails on an edited or added hub file;
#   7. `just hub-core-bump` to a newer release rewrites hub/, moves the pin, and leaves every
#      company-owned file as the company left it; the version check fails on a part at another version;
#   8. a stack with only some of the apps gets only those, and copier insists on image_registry;
#   9. server monitoring signs in to Grafana Cloud with its own keys, runs the SMART
#      exporter unless it is off, runs the apps' OTLP receiver on the edge network only when it is on,
#      listens on loopback only, and `just monitoring grafana-load` loads the
#      folder, contact points, the stack's alert rules and the dashboard through Grafana's HTTP API
#      (a fake curl), with the backup alert only on a stack with Postgres;
#  10. Agno runs Hub Core's image at the pin, only with its key, on the shared database network, and on the
#      edge network and the ask-ai network it shares only with the ERP's backend as `agno`, with no port on the host, its database in postgres/databases.tsv, and the
#      company's agno/agents/ read-only; its start passes in exactly the ERP key of each agent
#      `agent-keys` lists and stops on a missing one, and `agent-keys` runs on no network (a fake docker).
#
# The template is this checkout's, uncommitted edits included, published as two releases (v0.0.1,
# then v0.0.2 with a changed hub file and a changed starter file) in a git repo of its own. Needs
# copier, just, docker (compose config only: no daemon work; the build steps use a fake docker),
# jq, openssl and shellcheck.
#
#   tests/ops-kit/self-test.sh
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

# The company's own app, `api`, on Hub Core's service recipes, as hub/README.md shows it.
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
# A company app with an image of its own: Hub Core's app-image recipes, and build-image.sh for the
# build. Its `prod-up` and `prod-update` pull the release's image, as Chatwoot's do.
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
for module in secrets server postgres chatwoot erpnext open-webui agno cloudflared monitoring api worker; do
    just --list "$module" >/dev/null || fail "just --list $module"
done
for dir in secrets postgres chatwoot erpnext open-webui agno cloudflared monitoring api worker; do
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
# The settings production requires, with sample values.
for key in API_TOKEN CLOUDFLARE_TUNNEL_TOKEN \
    CHATWOOT_FRONTEND_URL CHATWOOT_HUB_ORIGIN CHATWOOT_HUB_LOGIN_URL CHATWOOT_LOGOUT_REDIRECT_LINK \
    CHATWOOT_MAILER_SENDER_EMAIL CHATWOOT_SMTP_ADDRESS CHATWOOT_SMTP_PORT CHATWOOT_SMTP_DOMAIN \
    CHATWOOT_SMTP_ENABLE_STARTTLS_AUTO CHATWOOT_STORAGE_ENDPOINT CHATWOOT_STORAGE_REGION \
    CHATWOOT_STORAGE_BUCKET_NAME CHATWOOT_STORAGE_ACCESS_KEY_ID CHATWOOT_STORAGE_SECRET_ACCESS_KEY; do
    hub/secrets/set.sh prod "$key" sample
done
# Open WebUI's own settings with no default. Compose checks a required setting in every service,
# also one a command does not start, so only these stop it; a feature of the hub program names its own
# missing setting and stays off.
for env in dev prod; do
    for key in OPENWEBUI_OAUTH_ALLOWED_ROLES OPENWEBUI_OAUTH_ADMIN_ROLES ERPNEXT_HOST_NAME; do
        hub/secrets/set.sh "$env" "$key" sample
    done
done
for key in OPENWEBUI_PUBLIC_URL OPENWEBUI_S3_ENDPOINT_URL OPENWEBUI_S3_REGION_NAME OPENWEBUI_S3_BUCKET_NAME \
    OPENWEBUI_S3_ACCESS_KEY_ID OPENWEBUI_S3_SECRET_ACCESS_KEY; do
    hub/secrets/set.sh prod "$key" sample
done
# Each app's own justfile gets a recipe that runs its real compose commands: the company's
# extension point, and the company-owned change that the upgrade below must keep.
for app in postgres chatwoot erpnext agno; do
    printf '\n# The self-test.\n_compose-check:\n    {{dev}} config --quiet\n    {{prod}} config --quiet\n' >> "$app/justfile"
done
# Open WebUI's setup service waits for a profile and is checked too, and so is what `_up` starts.
printf '\n# The self-test.\n_compose-check:\n    {{dev}} --profile setup --profile terminal --profile ms365-mail config --quiet\n    {{prod}} --profile setup --profile terminal --profile ms365-mail config --quiet\n' >> open-webui/justfile
printf '\n_compose-base:\n    {{dev}} config --quiet open-webui hub-agents\n    {{prod}} config --quiet open-webui hub-agents\n' >> open-webui/justfile
for app in cloudflared api worker monitoring; do
    printf '\n# The self-test.\n_compose-check:\n    {{compose}} config --quiet\n' >> "$app/justfile"
done
printf 'services:\n  web:\n    environment:\n      ACME: "1"\n' >> chatwoot/compose.override.yaml
# Monitoring has nowhere to send without a Grafana Cloud sign-in, so compose refuses to start it.
if just monitoring _compose-check 2>/dev/null; then fail "compose started monitoring with no Grafana Cloud endpoint"; fi
# The monitoring app's own Grafana Cloud sign-in.
hub/secrets/set.sh prod MONITORING_OTEL_ENDPOINT https://otlp-2.example.test/otlp
hub/secrets/set.sh prod MONITORING_OTEL_USERNAME 654321
hub/secrets/set.sh prod MONITORING_OTEL_PASSWORD monitoring-token
for app in postgres chatwoot erpnext open-webui agno cloudflared api worker monitoring; do
    just "$app" _compose-check || fail "docker compose config for $app"
done
# A stack with no GoTo account, no desk keys and no hub API key yet still starts Open WebUI and the
# hub program, with the features that lack a key off.
just open-webui _compose-base || fail "docker compose config for open-webui and hub-agents without the features' keys"
# The rest of the programs' keys, with sample values.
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
# The Hub terminal is off until it is turned on and has a key. `_services` lists what compose starts.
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
# Nothing of the company reaches the terminal: its one volume is its own home folder, it is on a
# network with Open WebUI alone, its logs are capped like the other services', and Open WebUI gets
# the terminal's key only through setup (which writes it into the connection).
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
# The Microsoft 365 mail server (ms365-mail) is off until it is turned on and has all four settings,
# and `ms365-mail-profile.sh --missing` names each one that is empty.
printf '\n_mail-missing:\n    {{prod}} config --quiet\n    @../hub/open-webui/ms365-mail-profile.sh --missing | tr %s " "\n' "'\\n'" >> open-webui/justfile
[ "$(just open-webui _services)" = "hub-agents open-webui " ] || fail "the services with the mail server off: $(just open-webui _services)"
# A company that does not use it never pulls or creates its image: `pull` and `up` take the images of the
# services in the command, and the mail profile is not in it.
# The Open WebUI image is checked once, in the production names below; here it is read from compose.
printf '\n_images:\n    {{prod}} --profile setup config --images | sort -u | tr %s " "\n' "'\\n'" >> open-webui/justfile
printf '\n_webui-image:\n    {{prod}} config --images open-webui\n' >> open-webui/justfile
webui_image=$(just open-webui _webui-image)
[ "$(just open-webui _images)" = "ghcr.io/lateef-khan/hub-agents:0.0.1 $webui_image " ] \
    || fail "the images with the mail server off: $(just open-webui _images)"
# `just secrets init` generated the bridge key; the company fills the other three.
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
# Only Open WebUI reaches it, on the mail network. Its logs are capped like the other services', and its
# settings are the company's own Microsoft app login, the key Open WebUI signs in with, and the
# company's own tool list.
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
# The hub program gets its keys under their own names. In dev, the local Chatwoot is reached on the
# shared network, and desk reaches the ERP at the internal address when one is set. Every feature
# finds its inboxes in the company's chatwoot/inboxes.tsv, which the program reads where the setting
# says.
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
# A fake Chatwoot: curl writes each call (method, path, body) to a log and answers as Chatwoot's
# account API does. Its inboxes are FAKE_CHATWOOT_INBOXES (Chatwoot's inbox list); an inbox it makes
# is 30, 31, ...; every inbox has the member 4; there is no bot yet, and the bot it makes is 5. It
# refuses the call FAKE_CHATWOOT_REFUSE ("<method> <path>") as curl --fail-with-body does. The
# compose command stands in for the Rails runner that prints the Platform App's token.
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
# Chatwoot has the phone's API inbox, and an email inbox the company connected by hand.
chatwoot_inboxes='{"payload":[{"id":21,"name":"Phone","channel_type":"Channel::Api"},{"id":23,"name":"Email","channel_type":"Channel::Email"}]}'
# The company's inboxes: the phone's; a site and a WhatsApp number, both answered by the guest model
# (the WhatsApp inbox is not connected yet); and an email inbox only staff answer.
company_inboxes="$(printf '%s\n' "# The company's inboxes." "Phone	api	phone" \
    "Website	website	chat guest	https://www.example.com" "WhatsApp	existing	chat guest" "Email	existing	staff")"
# run_setup <phone webhook secret> <call log on> <chat address> <inbox file>: runs desk-setup.sh
# against the fake with those settings and that inbox file.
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
# setup <the same>: runs it, and prints every call it made that changes an inbox or a bot, in order.
setup() {
    run_setup "$@" || fail "desk-setup.sh: $(cat "$work/chatwoot.out")"
    { grep -E '^(POST|PATCH|PUT|DELETE) /(inbox|agent_bots)' "$chatwoot_log" || true; } \
        | sed -E 's/^(POST \/agent_bots|POST \/inboxes\/[0-9]+\/set_agent_bot) .*/\1/' \
        | tr '\n' ';'
}
secret() { grep -m1 "^$1=" secrets/dev.env | cut -d= -f2-; }
# The starter file lists no inbox: with every feature off setup makes none and no bot.
[ "$(setup "" "" "" "$(cat "$work/inboxes.tsv")")" = "" ] || fail "setup with the starter inbox file made: $(cat "$chatwoot_log")"
[ "$(secret CHATWOOT_PLATFORM_TOKEN)" = "platform-sample-token" ] \
    || fail "the Platform App token setup wrote: $(secret CHATWOOT_PLATFORM_TOKEN)"
# The phone on with the starter file: the bot, joined to no inbox, and setup says what is missing.
[ "$(setup sample "" "" "$(cat "$work/inboxes.tsv")")" = "POST /agent_bots;" ] \
    || fail "setup with the phone on and no inbox listed made: $(cat "$chatwoot_log")"
grep -q 'no inbox in chatwoot/inboxes.tsv is answered by phone' "$work/chatwoot.out" \
    || fail "setup did not say no inbox is answered by phone: $(cat "$work/chatwoot.out")"
[ "$(secret CHATWOOT_BOT_TOKEN)" = "bot-sample-token" ] || fail "the bot token setup wrote: $(secret CHATWOOT_BOT_TOKEN)"
# The call log and the chats on, with the company's inboxes: setup keeps the phone's inbox, makes the
# Website inbox in the brand colour and puts the staff of the other inboxes in it, and joins the bot
# to the phone's inbox and the chat inbox it has; the WhatsApp inbox is named as not connected.
[ "$(setup "" true http://hub-agents:8801/chat "$company_inboxes")" = "PATCH /inboxes/21 {\"enable_auto_assignment\":false};POST /inboxes {\"name\":\"Website\",\"channel\":{\"type\":\"web_widget\",\"website_url\":\"https://www.example.com\",\"widget_color\":\"#015BB5\"}};PATCH /inboxes/30 {\"out_of_office_message\":\"\",\"enable_auto_assignment\":false,\"channel\":{\"website_url\":\"https://www.example.com\",\"widget_color\":\"#015BB5\"}};POST /inbox_members {\"inbox_id\":30,\"user_ids\":[4]};POST /agent_bots;POST /inboxes/21/set_agent_bot;POST /inboxes/30/set_agent_bot;PATCH /agent_bots/5 {\"outgoing_url\":\"http://hub-agents:8801/chat/chatwoot\"};" ] \
    || fail "setup with the call log and the chats on made: $(cat "$chatwoot_log")"
grep -q "Chatwoot has no inbox named 'WhatsApp' yet" "$work/chatwoot.out" \
    || fail "setup did not name the WhatsApp inbox that is not connected: $(cat "$work/chatwoot.out")"
# The phone on and the chats off: the bot joins only the phone's inbox.
[ "$(setup sample "" "" "$company_inboxes" | tr ';' '\n' | grep 'agent_bot' | tr '\n' ';')" = "POST /agent_bots;POST /inboxes/21/set_agent_bot;" ] \
    || fail "setup with only the phone on joined the bot to: $(cat "$chatwoot_log")"
# A line setup cannot read stops it before it changes anything, and names the line.
run_setup "" "" "" "$(printf '%s\n' "# inboxes" "Website	website	chat	https://www.example.com")" \
    && fail "setup took a chat inbox with no model"
grep -q 'line 2 of chatwoot/inboxes.tsv' "$work/chatwoot.out" \
    || fail "setup did not name the line with no model: $(cat "$work/chatwoot.out")"
grep -q -E '^(POST|PATCH)' "$chatwoot_log" && fail "setup changed Chatwoot before it read the whole inbox file: $(cat "$chatwoot_log")"
# Chatwoot refusing to make an inbox stops setup there, with an error.
FAKE_CHATWOOT_REFUSE="POST /inboxes" run_setup "" "" "" "$company_inboxes" \
    && fail "setup went on after Chatwoot refused to make an inbox: $(cat "$chatwoot_log")"
[ "$(tail -n 1 "$chatwoot_log" | cut -d' ' -f1-2)" = "POST /inboxes" ] \
    || fail "setup called Chatwoot after it refused to make an inbox: $(cat "$chatwoot_log")"
# widget-snippet takes the token of the one Website inbox of the file, found in Chatwoot by name.
printf '%s\n' "$company_inboxes" > chatwoot/inboxes.tsv
snippet="$(PATH="$chatwoot_bin:$PATH" FAKE_CHATWOOT_URL=https://desk.example.test FAKE_CHATWOOT_LOG="$chatwoot_log" \
    FAKE_CHATWOOT_INBOXES='{"payload":[{"id":30,"name":"Website","channel_type":"Channel::WebWidget","website_token":"site-token"}]}' \
    hub/chatwoot/widget-snippet.sh dev)" || fail "widget-snippet.sh with one Website inbox listed"
grep -q 'websiteToken: "site-token"' <<<"$snippet" || fail "the widget snippet's token: $snippet"
cp "$work/inboxes.tsv" chatwoot/inboxes.tsv
hub/secrets/set.sh dev OPENWEBUI_PHONE_WEBHOOK_SECRET sample
hub/secrets/set.sh dev OPENWEBUI_CALLS_ENABLED ""
hub/secrets/set.sh dev OPENWEBUI_CHAT_BOT_URL ""

# Chatwoot's worker sends the agent bot's webhooks, so it is on the shared network with hub-agents.
printf '\n_worker:\n    {{prod}} config --format json | jq -r %s\n' "'.services.worker.networks | keys | join(\" \")'" >> chatwoot/justfile
[ "$(just chatwoot _worker)" = "db default edge" ] || fail "the Chatwoot worker's networks: $(just chatwoot _worker)"
# The names carry STACK_NAME and nothing else, so a stack keeps its volumes and networks.
printf '\n_names:\n    {{prod}} config --format json | jq -r %s\n' \
    "'[.name, .services.postgres.container_name, .services.postgres.image, .services.postgres.pull_policy, .volumes.data.name, .networks.db.name] | join(\" \")'" >> postgres/justfile
printf '\n_backup-image:\n    {{prod}} --profile backup config --format json | jq -r %s\n' "'.services.backup.image'" >> postgres/justfile
printf '\n_names:\n    {{prod}} config --format json | jq -r %s\n' \
    "'[.name, .services.web.image, .services.web.environment.ACME, .networks.edge.name, .networks.db.name] | join(\" \")'" >> chatwoot/justfile
[ "$(just postgres _names)" = "acme-postgres-prod acme-postgres ghcr.io/lateef-khan/hub-postgres:0.0.1 never acme-postgres-prod_data acme-db" ] \
    || fail "the production Postgres names: $(just postgres _names)"
# The backup container runs the same Hub Core image, at the pin.
[ "$(just postgres _backup-image)" = "ghcr.io/lateef-khan/hub-postgres:0.0.1" ] || fail "the backup container's image: $(just postgres _backup-image)"
[ "$(just chatwoot _names)" = "acme-chatwoot-prod ghcr.io/acme/acme-chatwoot:local 1 acme-edge acme-db" ] \
    || fail "the production Chatwoot names, with the override: $(just chatwoot _names)"
# Every ERP service runs the one image, which compose never pulls.
printf '\n_image:\n    {{prod}} config --format json | jq -r %s\n' \
    "'[.services.configurator.image, .services.backend.image, .services.scheduler.image, .services.backend.pull_policy] | join(\" \")'" >> erpnext/justfile
[ "$(just erpnext _image)" = "ghcr.io/acme/acme-erpnext:local ghcr.io/acme/acme-erpnext:local ghcr.io/acme/acme-erpnext:local never" ] \
    || fail "the ERP image: $(just erpnext _image)"
# The backend is on its own project's network and the ask-ai network it shares only with Agno, never on the edge network.
printf '\n_backend-networks:\n    {{prod}} config --format json | jq -c %s\n' \
    "'[.networks[.services.backend.networks | keys[]].name] | sort'" >> erpnext/justfile
[ "$(just erpnext _backend-networks)" = '["acme-ask-ai","acme-erpnext-prod_default"]' ] \
    || fail "the ERP backend's networks: $(just erpnext _backend-networks)"
# The configurator points the framework's PDF maker at the image's Chromium (chromium_path in
# sites/common_site_config.json) when the program is there and the key is empty, and leaves a value the
# company set. The framework version 16 reads the key as `frappe.get_common_site_config().get("chromium_path")`
# (frappe/utils/print_utils.py). The command runs here with a fake bench that records its arguments.
printf '\n_configurator:\n    {{prod}} config --format json | jq -r %s\n' \
    "'.services.configurator | [.environment.HUB_CHROMIUM_PATH, (.command | join(\" \"))] | join(\"|\")'" >> erpnext/justfile
configurator_line="$(just erpnext _configurator)"
[ "${configurator_line%%|*}" = "/usr/bin/chromium-headless-shell" ] \
    || fail "the configurator's Chromium path: ${configurator_line%%|*}"
# compose config prints $ as $$ so that compose does not read it; the container's shell sees one $.
configurator_command="${configurator_line#*|}"
configurator_command="${configurator_command//\$\$/\$}"
fake_bin="$work/configurator-bin"
mkdir -p "$fake_bin"
# shellcheck disable=SC2016 # the fake bench's $* and $FAKE_BENCH_LOG expand when it runs, not here
printf '#!/usr/bin/env bash\necho "$*" >> "$FAKE_BENCH_LOG"\n' > "$fake_bin/bench"
chmod +x "$fake_bin/bench"
# Prints what the configurator told bench about $3 (chromium_path unless given). $1 is "yes" when the image
# has the Chromium program, $2 is the common_site_config.json it starts with.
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
# The same command points the realtime server's sign-in call at the backend, for every site on the bench, unless the
# company already set the keys. The framework version 16.54 (frappe/frappe#40312) reads webserver_host and webserver_port in
# realtime/utils.js and sends the socket's X-Frappe-Site-Name, which gunicorn uses to pick the site.
[ "$(run_configurator no '{"db_host":"db"}' webserver)" = "$(printf 'set-config -g webserver_host backend\nset-config -gp webserver_port 8000')" ] \
    || fail "the configurator should point webserver_host and webserver_port at the backend"
[ -z "$(run_configurator no '{"webserver_host":"web","webserver_port":9001}' webserver)" ] \
    || fail "the configurator changed a webserver_host and webserver_port the company set"
printf '\n_names:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'[.name, .services.\"open-webui\".environment.STORAGE_PROVIDER, .services.\"open-webui\".image, .services.\"hub-agents\".image] | join(\" \")'" >> open-webui/justfile
# Open WebUI v0.13.3 stores uploads in S3 in prod; Open WebUI and the programs are Hub Core's images at the Hub Core release.
[ "$(just open-webui _names)" = "acme-open-webui-prod s3 ghcr.io/lateef-khan/hub-open-webui:0.0.1 ghcr.io/lateef-khan/hub-agents:0.0.1" ] \
    || fail "the production Open WebUI names: $(just open-webui _names)"
# How the Hub uses files and memories, and the two ports of the hub program with the address Open WebUI
# reaches its knowledge search at. Open WebUI v0.13.0 reads the first two only on a new database, so
# `just open-webui setup` writes the same values into one that exists.
printf '\n_defaults:\n    {{dev}} config --format json | jq -r %s\n' \
    "'[.services.\"open-webui\".environment.ENABLE_MEMORY_SYSTEM_CONTEXT, .services.\"open-webui\".environment.BYPASS_EMBEDDING_AND_RETRIEVAL, .services.\"hub-agents\".environment.OPENWEBUI_HUB_PUBLIC_PORT, .services.\"hub-agents\".environment.OPENWEBUI_HUB_PRIVATE_PORT, .services.\"hub-agents\".environment.OPENWEBUI_KB_ALLOWED_HOSTS] | join(\" \")'" >> open-webui/justfile
[ "$(just open-webui _defaults)" = "false true 8800 8801 hub-agents:8801" ] \
    || fail "the Open WebUI defaults and the hub ports: $(just open-webui _defaults)"
# Open WebUI allows browsers to call it from its public address and the Chatwoot desk's, not from
# every origin. The desk is Chatwoot's own default on dev, and left out in prod while it has no address.
printf '\n_cors:\n    {{dev}} config --format json | jq -r %s\n' "'.services.\"open-webui\".environment.CORS_ALLOW_ORIGIN'" >> open-webui/justfile
printf '\n_cors-prod:\n    {{prod}} config --format json | jq -r %s\n' "'.services.\"open-webui\".environment.CORS_ALLOW_ORIGIN'" >> open-webui/justfile
[ "$(just open-webui _cors)" = "http://localhost:3080;http://desk.acme.localhost:53000" ] || fail "the dev CORS origins: $(just open-webui _cors)"
hub/secrets/set.sh prod CHATWOOT_FRONTEND_URL https://desk.example.test
[ "$(just open-webui _cors-prod)" = "sample;https://desk.example.test" ] || fail "the prod CORS origins: $(just open-webui _cors-prod)"
hub/secrets/set.sh prod CHATWOOT_FRONTEND_URL sample
# Open WebUI's OTLP/HTTP exporters take the whole URL of each signal, so the app adds the path.
printf '\n_otel:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'[.services.\"open-webui\".environment.ENABLE_OTEL, .services.\"open-webui\".environment.OTEL_EXPORTER_OTLP_ENDPOINT, .services.\"open-webui\".environment.OTEL_METRICS_EXPORTER_OTLP_ENDPOINT, .services.\"hub-agents\".environment.OTEL_EXPORTER_OTLP_ENDPOINT, .services.\"open-webui\".environment.ENABLE_OTEL_METRICS, .services.\"open-webui\".environment.OTEL_PYTHON_FASTAPI_EXCLUDED_URLS] | join(\" \")'" >> open-webui/justfile
hub/secrets/set.sh prod OPENWEBUI_OTEL_ENDPOINT https://otel.example.test/otlp
# Only agent data is sent: no Open WebUI metrics, and no spans for the polled paths.
[ "$(just open-webui _otel)" = "true https://otel.example.test/otlp/v1/traces https://otel.example.test/otlp/v1/metrics https://otel.example.test/otlp false /health,/ws/socket.io,/static,/api/v1/models/model/profile/image" ] \
    || fail "the Open WebUI telemetry settings: $(just open-webui _otel)"
hub/secrets/set.sh prod OPENWEBUI_OTEL_ENDPOINT ""
# The sign-in button and app name follow the brand; without a brand name Open WebUI keeps its own.
printf '\n_brand:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'[.services.\"open-webui\".environment.OAUTH_PROVIDER_NAME // \"unset\", .services.\"open-webui\".environment.WEBUI_NAME // \"unset\"] | join(\"|\")'" >> open-webui/justfile
[ "$(just open-webui _brand)" = "Acme|Acme" ] || fail "the Open WebUI brand names: $(just open-webui _brand)"
cp brand/brand.env "$work/brand.env"
sed -i "s|^BRAND_NAME=.*|BRAND_NAME=Joe's #1 \$HOME|" brand/brand.env
# `compose config` shows a literal $ as $$, so this is the name with a literal $HOME in it.
[ "$(just open-webui _brand)" = "Joe's #1 \$\$HOME|Joe's #1 \$\$HOME" ] || fail "a tricky brand name: $(just open-webui _brand)"
sed -i 's|^BRAND_NAME=.*|BRAND_NAME=|' brand/brand.env
[ "$(just open-webui _brand)" = "unset|unset" ] || fail "an empty brand name must leave both unset: $(just open-webui _brand)"
sed -i '/^BRAND_NAME=/d' brand/brand.env
[ "$(just open-webui _brand)" = "unset|unset" ] || fail "a missing brand name must leave both unset: $(just open-webui _brand)"
rm brand/brand.env
[ "$(just open-webui _brand)" = "unset|unset" ] || fail "a missing brand.env must leave both unset: $(just open-webui _brand)"
cp "$work/brand.env" brand/brand.env
# The brand logo is the agents' picture: its path inside the setup container, or empty with no file.
printf '\n_logo:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'.services.setup.environment.OPENWEBUI_SETUP_LOGO'" >> open-webui/justfile
[ -z "$(just open-webui _logo)" ] || fail "no logo file, yet the picture is set: $(just open-webui _logo)"
mkdir -p brand/logos
: > brand/logos/logo.png
[ "$(just open-webui _logo)" = "/brand/logos/logo.png" ] || fail "the logo path: $(just open-webui _logo)"
rm brand/logos/logo.png
# A signed-in session must survive a container replace: compose refuses to start without a fixed key.
hub/secrets/set.sh prod OPENWEBUI_WEBUI_SECRET_KEY ""
if just open-webui _compose-check 2>/dev/null; then fail "compose started Open WebUI without WEBUI_SECRET_KEY"; fi
hub/secrets/set.sh prod OPENWEBUI_WEBUI_SECRET_KEY sample

step "Server monitoring signs in to Grafana Cloud and loads its dashboard and alerts"
# Alloy sends with the monitoring app's own keys, and reads drive health from the SMART exporter
# unless MONITORING_SMART is false.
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
# The apps' OTLP receiver runs only when the company turns it on. It joins the stack's edge network
# only, where the apps are, publishes no port, and sends with the monitoring app's own sign-in.
printf '\n_otlp:\n    {{compose}} config --format json | jq -c %s\n' \
    "'[.networks[.services.otlp.networks | keys[]].name, .services.otlp.networks.edge.aliases, (.services.otlp.ports // []), .services.otlp.environment.OTEL_ENDPOINT]'" >> monitoring/justfile
hub/secrets/set.sh prod MONITORING_OTLP_RECEIVER true
[ "$(just monitoring _services)" = "alloy otlp smart " ] || fail "the monitoring services with the OTLP receiver on: $(just monitoring _services)"
[ "$(just monitoring _otlp)" = '["acme-edge",["alloy-otlp"],[],"https://otlp-2.example.test/otlp"]' ] \
    || fail "the OTLP receiver's network, address, ports or sign-in: $(just monitoring _otlp)"
hub/secrets/set.sh prod MONITORING_OTLP_RECEIVER ""
# The agents share the host's network, so each one listens on the host's loopback only, never on a
# public address.
printf '\n_listen:\n    {{compose}} config --format json | jq -c %s\n' \
    "'[.services[].command[] | select(test(\"listen\"))] | sort'" >> monitoring/justfile
[ "$(just monitoring _listen)" = '["--server.http.listen-addr=127.0.0.1:12345","--web.listen-address=127.0.0.1:9633"]' ] \
    || fail "the monitoring agents' listen addresses: $(just monitoring _listen)"

# A fake Grafana: curl writes each call (method, path, body) to a log and answers as Grafana Cloud's
# HTTP API does. Its data sources are a Grafana Cloud stack's, decoys included.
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
# With no alert destination, nothing is loaded, and the message names both settings.
: > "$grafana_log"
if env "${grafana_env[@]}" just monitoring grafana-load >"$work/grafana.out" 2>&1; then
    fail "grafana-load ran with no alert destination"
fi
{ grep -q MONITORING_ALERT_EMAILS "$work/grafana.out" && grep -q MONITORING_ALERT_GOOGLE_CHAT_URL "$work/grafana.out"; } \
    || fail "grafana-load without a destination does not name the settings: $(cat "$work/grafana.out")"
[ ! -s "$grafana_log" ] || fail "grafana-load called Grafana with no alert destination: $(cat "$grafana_log")"
# A first load, to email: the folder, the email contact point, the stack's rule group and the dashboard.
hub/secrets/set.sh prod MONITORING_ALERT_EMAILS "ops@example.test;it@example.test"
env "${grafana_env[@]}" just monitoring grafana-load >"$work/grafana.out" 2>&1 || fail "grafana-load: $(cat "$work/grafana.out")"
grep -q '^POST /api/folders {"uid":"hub-core","title":"Hub Core"}$' "$grafana_log" || fail "grafana-load did not make the folder: $(cat "$grafana_log")"
grep '^POST /api/v1/provisioning/contact-points ' "$grafana_log" | cut -d' ' -f3- | jq -c '{name, type, settings}' > "$work/contact-points"
[ "$(cat "$work/contact-points")" = '{"name":"Hub Core acme","type":"email","settings":{"addresses":"ops@example.test;it@example.test"}}' ] \
    || fail "the email contact point: $(cat "$work/contact-points")"
rules="$(grep '^PUT /api/v1/provisioning/folder/hub-core/rule-groups/acme ' "$grafana_log" | cut -d' ' -f3-)"
[ -n "$rules" ] || fail "grafana-load did not write the acme rule group: $(cat "$grafana_log")"
# The captain's alerts, and the one that says the server stopped sending.
[ "$(jq -c '[.rules[].title] | sort' <<<"$rules")" = '["acme: a container is down","acme: a container keeps restarting","acme: a container writes errors","acme: a disk is over 80% full","acme: a drive reports a failed health check","acme: a drive reports media errors","acme: an NVMe drive reports a critical warning","acme: the last database backup is older than 1 day","acme: the server stopped sending"]' ] \
    || fail "the acme alert rules: $(jq -c '[.rules[].title]' <<<"$rules")"
[ "$(jq -c '[.rules[].data[0].datasourceUid] | unique' <<<"$rules")" = '["logs-uid","prom-uid"]' ] \
    || fail "the rules' data sources: $(jq -c '[.rules[].data[0].datasourceUid] | unique' <<<"$rules")"
# Alloy sends only error lines and the backup's success line, so the errors alert counts every other line.
errors_expr="$(jq -r '.rules[] | select(.title == "acme: a container writes errors") | .data[0].model.expr' <<<"$rules")"
[ "$errors_expr" = 'sum by (service_name) (count_over_time({service_namespace="acme"} != "backup command end: completed successfully" [10m]))' ] \
    || fail "the errors alert does not count every line but the backup's success line: $errors_expr"
jq -e 'all(.rules[]; (.data[0].model.expr | contains("\"acme\"")) and .notification_settings.receiver == "Hub Core acme" and .folderUID == "hub-core" and .ruleGroup == "acme")' <<<"$rules" >/dev/null \
    || fail "a rule that is not the acme stack's, or not sent to its contact point: $rules"
grep '^POST /api/dashboards/db ' "$grafana_log" | cut -d' ' -f3- | jq -e '.folderUid == "hub-core" and .overwrite == true and .dashboard.uid == "hub-core-server"' >/dev/null \
    || fail "grafana-load did not write the dashboard: $(cat "$grafana_log")"
# Again, now to Google Chat as well: the email contact point is updated in place and the chat one added.
hub/secrets/set.sh prod MONITORING_ALERT_GOOGLE_CHAT_URL "https://chat.googleapis.com/v1/spaces/AAA/messages?key=chat-secret-key"
: > "$grafana_log"
env "${grafana_env[@]}" FAKE_GRAFANA_FOLDER=1 FAKE_GRAFANA_CONTACT_POINTS='[{"uid":"acme-email","name":"Hub Core acme","type":"email"}]' \
    just monitoring grafana-load >"$work/grafana.out" 2>&1 || fail "grafana-load again: $(cat "$work/grafana.out")"
grep '^PUT /api/v1/provisioning/contact-points/acme-email ' "$grafana_log" | cut -d' ' -f3- | jq -e '.type == "email"' >/dev/null \
    || fail "grafana-load did not update the email contact point: $(cat "$grafana_log")"
[ "$(grep '^POST /api/v1/provisioning/contact-points ' "$grafana_log" | cut -d' ' -f3- | jq -c '{name, type, settings}')" \
    = '{"name":"Hub Core acme","type":"googlechat","settings":{"url":"https://chat.googleapis.com/v1/spaces/AAA/messages?key=chat-secret-key"}}' ] \
    || fail "the Google Chat contact point: $(cat "$grafana_log")"
# The token and the chat webhook (its URL holds a key) are never printed.
! grep -q -e glsa_sample-grafana-token -e chat-secret-key "$work/grafana.out" || fail "grafana-load printed a secret: $(cat "$work/grafana.out")"
# From email to Google Chat only: Grafana does not remove the last integration of a contact point
# that rules use, so the chat one is added before the email one is removed.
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

step "just erpnext setup drops a gone AI agent's key line, and agent-key-rotate writes one agent's new key"
# A fake docker plays the ERP container and the hub program. `agent-keys` prints FAKE_AGENT_KEYS;
# site setup prints FAKE_SITE_SETUP and logs the agent it was asked to give a new key.
erp_bin="$work/erp-bin" erp_log="$work/erp.log"
mkdir -p "$erp_bin" brand/logos
cat > "$erp_bin/docker" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >> "$FAKE_DOCKER_LOG"
case " $* " in
    *" ps --quiet backend "*) echo backend-id ;;
    *" setup agent-keys ERPNEXT_AGENT_AUTH "*) printf '%s\n' "$FAKE_AGENT_KEYS" ;;
    *" python -m app.agent_keys ERPNEXT_AGENT_AUTH "*) printf '%s\n' "${FAKE_AGNO_AGENT_KEYS:-}" ;;
    *" python -m app.ask_ai "*) printf '%s\n' "${FAKE_ASK_AI:-}" ;;
    *" backend bash -c "*)
        case "${*: -1}" in
            *encryption_key*) echo "$ENCRYPTION_KEY" ;;
            *list-apps*) printf '%s\n' erpnext crm payments webshop erpnext_s3_integration hub_erp ;;
            *site_setup.run.run*)
                echo "rotate=${AI_AGENT_ROTATE:-}" "agents=$(tr '\n' ',' <<<"$AI_AGENTS")" >> "$FAKE_DOCKER_LOG"
                echo "ask_ai=${ASK_AI_AGENT:-} at ${AGNO_URL:-}" >> "$FAKE_DOCKER_LOG"
                printf '%s' "${FAKE_SITE_SETUP:-}" ;;
        esac ;;
esac
FAKE
chmod +x "$erp_bin/docker"
printf 'png' > brand/logos/logo.png
erp() {
    PATH="$erp_bin:$PATH" FAKE_DOCKER_LOG="$erp_log" FAKE_AGENT_KEYS='mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER' \
        just erpnext "$@" >> "$work/erp.out" 2>&1 || fail "just erpnext $*: $(cat "$work/erp.out")"
}
hub/secrets/set.sh dev ERPNEXT_AGENT_AUTH_MAIL_DRAFTER '"token m-key:m-secret"'
hub/secrets/set.sh dev ERPNEXT_AGENT_AUTH_OLD_AGENT '"token o-key:o-secret"'
hub/secrets/set.sh dev ERPNEXT_AGENT_AUTHORITY keep
grep -v '^ERPNEXT_AGENT_AUTH_OLD_AGENT=' secrets/dev.env > "$work/dev.env.after-setup"
erp setup dev
cmp -s secrets/dev.env "$work/dev.env.after-setup" \
    || fail "setup must take out the gone agent's line and nothing else: $(diff "$work/dev.env.after-setup" secrets/dev.env)"
grep -q '^rotate= ' "$erp_log" || fail "a plain setup must ask for no new key: $(cat "$erp_log")"
: > "$erp_log"
FAKE_SITE_SETUP='AI_AGENT_PAIR mail-drafter n-key n-secret' erp agent-key-rotate dev mail-drafter
grep -q '^rotate=mail-drafter ' "$erp_log" || fail "agent-key-rotate must ask site setup for mail-drafter's new key: $(cat "$erp_log")"
grep -qx 'ERPNEXT_AGENT_AUTH_MAIL_DRAFTER="token n-key:n-secret"' secrets/dev.env || fail "agent-key-rotate did not write the new key"
! grep -q -e 'n-secret' -e 'm-secret' -e 'o-secret' "$work/erp.out" || fail "a key reached the output: $(cat "$work/erp.out")"

# An agent in both apps (open-webui/agents.yaml and agno/agents/) is one ERP user with one key; the Agno-only
# agent gets its own.
: > "$erp_log"
FAKE_AGNO_AGENT_KEYS=$'mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\norder-reader ERPNEXT_AGENT_AUTH_ORDER_READER' \
    FAKE_SITE_SETUP='AI_AGENT_PAIR order-reader r-key r-secret' erp setup dev
grep -qx 'rotate= agents=mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER,order-reader ERPNEXT_AGENT_AUTH_ORDER_READER,' "$erp_log" \
    || fail "site setup must get each agent once: $(cat "$erp_log")"
[ "$(grep -c '^ERPNEXT_AGENT_AUTH_' secrets/dev.env)" = 2 ] || fail "one key line per agent: $(grep '^ERPNEXT_AGENT_AUTH_' secrets/dev.env)"
grep -qx 'ERPNEXT_AGENT_AUTH_MAIL_DRAFTER="token n-key:n-secret"' secrets/dev.env || fail "the shared agent's key must stay as it is"
grep -qx 'ERPNEXT_AGENT_AUTH_ORDER_READER="token r-key:r-secret"' secrets/dev.env || fail "setup did not write the Agno agent's key"

# Two ids, one in each app, with one key name would be two ERP users with one key line: setup stops first.
: > "$erp_log"
if output="$(PATH="$erp_bin:$PATH" FAKE_DOCKER_LOG="$erp_log" FAKE_AGENT_KEYS='mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER' \
    FAKE_AGNO_AGENT_KEYS='mail_drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER' just erpnext setup dev 2>&1)"; then
    fail "setup took mail-drafter and mail_drafter with one key name"
fi
[[ "$output" == *"The agent mail-drafter of open-webui/agents.yaml and the agent mail_drafter of agno/agents/ give the same key name ERPNEXT_AGENT_AUTH_MAIL_DRAFTER"* ]] \
    || fail "the refusal must name both agents and the key: $output"
! grep -q 'site_setup.run.run' "$erp_log" || fail "setup ran site setup with two ids for one key"

# The Ask AI chat gets the agent agno/agents/ names as ASK_AI, at the stack's Agno; Agno gets the site's
# public key, the one line site setup prints. A setup without ASK_AI connects nothing.
: > "$erp_log"
erp setup dev
grep -qx 'ask_ai= at ' "$erp_log" || fail "with no ASK_AI, site setup must get no Ask AI agent: $(cat "$erp_log")"
: > "$erp_log"
FAKE_ASK_AI=order-reader FAKE_SITE_SETUP=$'RUN_NOTE_KEY ssh-ed25519 AAAA-site-key\n' erp setup dev
grep -qx 'ask_ai=order-reader at http://agno:7777' "$erp_log" || fail "site setup must get the ASK_AI agent and Agno's address: $(cat "$erp_log")"
grep -qx 'AGNO_JWT_VERIFICATION_KEY="ssh-ed25519 AAAA-site-key"' secrets/dev.env || fail "setup did not write the site's run note key for Agno"
grep -q 'wrote the site'"'"'s run note key to AGNO_JWT_VERIFICATION_KEY' "$work/erp.out" || fail "setup did not say it wrote Agno's key"
: > "$work/erp.out"
FAKE_SITE_SETUP=$'RUN_NOTE_KEY ssh-ed25519 AAAA-site-key\n' erp setup dev
! grep -q 'AGNO_JWT_VERIFICATION_KEY' "$work/erp.out" || fail "setup must not say it wrote a key it already had: $(cat "$work/erp.out")"
for key in ERPNEXT_AGENT_AUTH_MAIL_DRAFTER ERPNEXT_AGENT_AUTH_ORDER_READER ERPNEXT_AGENT_AUTHORITY; do
    hub/secrets/unset.sh dev "$key"
done
hub/secrets/set.sh dev AGNO_JWT_VERIFICATION_KEY ""
rm -f -- brand/logos/logo.png */.secrets.env

step "The image builds run the right docker build, and the registry logins the right logins"
# A fake docker writes each call to a log, and the checks below read it. Its `image inspect` says the
# image is missing, unless FAKE_DOCKER_HAVE_BASE is set. The registry holds the images named in
# FAKE_DOCKER_IN_REGISTRY, and FAKE_DOCKER_LABELS ("<image> <base tag>" per line) says which base an
# image starts from. FAKE_DOCKER_TAGS are the tags of the images on the machine, and
# FAKE_DOCKER_IN_USE the images its containers use.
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
logins() { grep -E '^(login|logout)' "$log" | tr '\n' '|'; }
base="ghcr.io/acme/acme-erpnext-frappe:base-$(hub/erpnext/base-inputs-hash.sh erpnext/apps.json | cut -c1-12)"
frappe_branch="$(grep -oP '^FRAPPE_BRANCH="\K[^"]+' hub/erpnext/build.sh)"

: > "$log"
HUB_CORE_LOCAL=1 fake just erpnext _build dev
[ "$(count '^build ')" = 2 ] || fail "a missing base image must give two docker builds: $(cat "$log")"
grep -qF -- "image inspect $base" "$log" || fail "the base image is not <registry>/<stack>-erpnext-frappe:base-<hash>: $(cat "$log")"
base_build="$(grep -E '^build --no-cache ' "$log")"
for part in "--build-arg FRAPPE_BRANCH=$frappe_branch" '--secret id=apps_json,src=apps.json' "--tag $base"; do
    [[ "$base_build" == *"$part"* ]] || fail "the base build lacks $part: $base_build"
done
app_build="$(grep -E '^build --build-context frappe=' "$log")"
for part in "frappe=docker-image://$base" '--build-arg HUB_CORE_VERSION=0.0.1' '--build-arg HUB_ERP_SOURCE=local' '--tag ghcr.io/acme/acme-erpnext:local image'; do
    [[ "$app_build" == *"$part"* ]] || fail "the app build lacks $part: $app_build"
done

: > "$log"
HUB_CORE_LOCAL=1 FAKE_DOCKER_HAVE_BASE=1 fake just erpnext _build dev
[ "$(count '^build ')" = 1 ] || fail "an existing base image must give one docker build: $(cat "$log")"

: > "$log"
HUB_CORE_LOCAL=1 fake just chatwoot _build dev
[ "$(count '^build ')" = 1 ] || fail "the Chatwoot build is one docker build: $(cat "$log")"
for part in '--build-context brand=../brand' '--build-arg HUB_CORE_VERSION=0.0.1' '--build-arg HUB_CHATWOOT_SOURCE=local' '--tag ghcr.io/acme/acme-chatwoot:local .'; do
    [[ "$(cat "$log")" == *"$part"* ]] || fail "the Chatwoot build lacks $part: $(cat "$log")"
done
[ -z "$(logins)" ] || fail "HUB_CORE_LOCAL=1 must log in nowhere: $(cat "$log")"

# Without the buildx plugin, each build stops before any docker build.
for app in chatwoot erpnext; do
    : > "$log"
    if HUB_CORE_LOCAL=1 FAKE_DOCKER_NO_BUILDX=1 fake just "$app" _build dev 2>/dev/null; then fail "the $app build must stop without buildx"; fi
    [ "$(count '^build ')" = 0 ] || fail "the $app build ran docker build without buildx: $(cat "$log")"
done

# Without HUB_CORE_LOCAL the build logs in to Hub Core's host with its token only, and out again,
# also when the company's keys are set for the same host.
hub/secrets/set.sh dev HUB_CORE_PACKAGES_USER hub-user
hub/secrets/set.sh dev HUB_CORE_PACKAGES_TOKEN hub-token
hub/secrets/set.sh dev IMAGES_REGISTRY_USER ci-user
hub/secrets/set.sh dev IMAGES_REGISTRY_TOKEN ci-token
: > "$log"
fake just chatwoot _build dev
[ "$(logins)" = "login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|" ] || fail "the build's logins: $(cat "$log")"
[[ "$(cat "$log")" == *"--build-arg HUB_CHATWOOT_SOURCE=registry"* ]] || fail "the registry build: $(cat "$log")"

# Each command logs in to the one host it names, with that host's keys, and out again.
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
# The image is the one RELEASE names, or CI's HUB_IMAGE_TAG, or local on a laptop.
[ "$(cd erpnext && just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-erpnext:local ] || fail "a laptop's image is not :local"
[ "$(cd erpnext && HUB_IMAGE_TAG=2026.11.1 just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-erpnext:2026.11.1 ] || fail "HUB_IMAGE_TAG does not name the image"
hub/secrets/set.sh prod IMAGES_REGISTRY_USER server-user
hub/secrets/set.sh prod IMAGES_REGISTRY_TOKEN server-token

# A ref that is not a release tag has no RELEASE file: nothing is pulled, built or started.
for recipe in "erpnext prod-update" "erpnext prod-up" "chatwoot prod-update" "chatwoot prod-up" "worker prod-update" "worker prod-up"; do
    : > "$log"
    # shellcheck disable=SC2086 # the recipe is the app and the recipe name: two words
    if out="$(fake just $recipe 2>&1)"; then fail "just $recipe ran without a RELEASE file"; fi
    [[ "$out" == *"No image for this ref. Cut a release tag."* ]] || fail "just $recipe did not say why: $out"
    { [ "$(count '^pull ')" = 0 ] && [ "$(count '^build ')" = 0 ] && [ "$(count ' up ')" = 0 ]; } || fail "just $recipe touched docker without a RELEASE file: $(cat "$log")"
done

echo 2026.11.1 > RELEASE
[ "$(cd erpnext && just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-erpnext:2026.11.1 ] || fail "the server's image is not the RELEASE file's"
[ "$(cd chatwoot && just --evaluate HUB_APP_IMAGE)" = ghcr.io/acme/acme-chatwoot:2026.11.1 ] || fail "the server's Chatwoot image is not the RELEASE file's"
line_of() { grep -n -- "$1" "$log" | head -1 | cut -d: -f1; }

# The ERP: pull, then back up the running site, then migrate and start, then remove old images.
: > "$log"
FAKE_DOCKER_TAGS="local 2026.9.9 2026.9.10 2026.10.1 2026.11.1 base-abc" FAKE_DOCKER_IN_USE="ghcr.io/acme/acme-erpnext:2026.10.1" fake just erpnext prod-update >/dev/null
[ "$(logins)" = "login ghcr.io --username server-user --password-stdin token=server-token|logout ghcr.io|" ] || fail "the server's pull must log in to the company's host only: $(cat "$log")"
[ "$(count '^build ')" = 0 ] || fail "prod-update built an image: $(cat "$log")"
pull="$(line_of '^pull ghcr.io/acme/acme-erpnext:2026.11.1$')"
backup="$(line_of 'bench --site erp backup --with-files')"
migrate="$(line_of 'up --detach configurator migrate')"
prune="$(line_of '^image ls ghcr.io/acme/acme-erpnext ')"
{ [ -n "$pull" ] && [ -n "$backup" ] && [ -n "$migrate" ] && [ -n "$prune" ] && [ "$pull" -lt "$backup" ] && [ "$backup" -lt "$migrate" ] && [ "$migrate" -lt "$prune" ]; } \
    || fail "prod-update must pull, back up, migrate, then prune (lines $pull $backup $migrate $prune): $(cat "$log")"
# image_keep is 3: the newest three releases stay. 2026.9.9 is the one older release left, and 2026.9.10 sorts above it.
{ [ "$(count '^rmi ')" = 1 ] && grep -qxF 'rmi ghcr.io/acme/acme-erpnext:2026.9.9' "$log"; } || fail "the server must remove only 2026.9.9: $(cat "$log")"

# A container's image stays even when it is older than image_keep.
: > "$log"
FAKE_DOCKER_TAGS="2026.7.1 2026.8.1 2026.9.1 2026.10.1 2026.11.1" FAKE_DOCKER_IN_USE="ghcr.io/acme/acme-erpnext:2026.8.1" fake hub/registry/prune-images.sh ghcr.io/acme/acme-erpnext 3 >/dev/null
{ [ "$(count '^rmi ')" = 1 ] && grep -qxF 'rmi ghcr.io/acme/acme-erpnext:2026.7.1' "$log"; } || fail "prune must keep an image a container uses: $(cat "$log")"

# Chatwoot: pull, migrate and restart, then prune.
: > "$log"
fake just chatwoot prod-update >/dev/null
pull="$(line_of '^pull ghcr.io/acme/acme-chatwoot:2026.11.1$')"
migrate="$(line_of 'up --detach migrate web worker')"
prune="$(line_of '^image ls ghcr.io/acme/acme-chatwoot ')"
{ [ -n "$pull" ] && [ -n "$migrate" ] && [ -n "$prune" ] && [ "$pull" -lt "$migrate" ] && [ "$migrate" -lt "$prune" ]; } \
    || fail "the Chatwoot prod-update must pull, migrate, then prune (lines $pull $migrate $prune): $(cat "$log")"
[ "$(count '^build ')" = 0 ] || fail "the Chatwoot prod-update built an image: $(cat "$log")"

# A company app with an image of its own gets the same: pull, start, prune.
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
# The company's keys are set for the same host, ghcr.io: the download still logs in with Hub Core's only.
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

# The server downloads the image, restarts on it, then removes the older ones past image_keep (3).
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

# The server never builds: HUB_CORE_LOCAL=1 is refused there before docker is touched.
for recipe in "_image prod" prod-up prod-update; do
    : > "$log"
    # shellcheck disable=SC2086 # the recipe and its argument: one or two words
    if out="$(HUB_CORE_LOCAL=1 HUB_CORE_ROOT="$repo" fake just postgres $recipe 2>&1)"; then fail "just postgres $recipe ran with HUB_CORE_LOCAL=1"; fi
    [[ "$out" == *"The server never builds hub-postgres"* ]] || fail "just postgres $recipe did not say why: $out"
    { [ "$(count '^build ')" = 0 ] && [ "$(count '^pull ')" = 0 ] && [ "$(count ' up ')" = 0 ]; } || fail "just postgres $recipe touched docker with HUB_CORE_LOCAL=1: $(cat "$log")"
done
unset HUB_CORE_PACKAGES_USER HUB_CORE_PACKAGES_TOKEN IMAGES_REGISTRY_USER IMAGES_REGISTRY_TOKEN
rm -f -- */.secrets.env

step "Postgres with the company's layer: built on hub-postgres on a laptop, pulled by release on the server"
# The Dockerfile takes ${HUB_CORE_VERSION} as it is: docker expands it, not the shell.
# shellcheck disable=SC2016
printf 'ARG HUB_CORE_VERSION\nFROM ghcr.io/lateef-khan/hub-postgres:${HUB_CORE_VERSION}\n' > postgres/Dockerfile
export HUB_CORE_PACKAGES_USER=hub-user HUB_CORE_PACKAGES_TOKEN=hub-token IMAGES_REGISTRY_USER=ci-user IMAGES_REGISTRY_TOKEN=ci-token
[ "$(just postgres _names)" = "acme-postgres-prod acme-postgres ghcr.io/acme/acme-postgres:local never acme-postgres-prod_data acme-db" ] \
    || fail "the production Postgres names with the company's layer: $(just postgres _names)"
[ "$(just postgres _backup-image)" = "ghcr.io/acme/acme-postgres:local" ] || fail "the backup container's image with the company's layer: $(just postgres _backup-image)"

# A laptop downloads hub-postgres with Hub Core's key only, then builds the layer on it at the pin.
: > "$log"
fake just postgres _image dev
[ "$(logins)" = "login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|" ] || fail "the layer build's logins: $(cat "$log")"
pull="$(line_of '^pull ghcr.io/lateef-khan/hub-postgres:0.0.1$')"
build="$(line_of '^build .*--tag ghcr.io/acme/acme-postgres:local ')"
{ [ -n "$pull" ] && [ -n "$build" ] && [ "$pull" -lt "$build" ]; } || fail "the laptop must pull hub-postgres, then build the layer: $(cat "$log")"
layer_build="$(grep -E '^build .*--tag ghcr.io/acme/acme-postgres:local ' "$log")"
[[ "$layer_build" == *'--build-arg HUB_CORE_VERSION=0.0.1'* && "$layer_build" == *' .' ]] || fail "the layer build must take the pin and the postgres folder: $layer_build"

# The server pulls the release's image with the company's key only, and refuses a ref with no RELEASE.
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
# A fake ssh runs the remote command in a folder that stands for the server's home.
mkdir "$work/server-home"
cat > "$work/bin/ssh" <<'FAKE'
#!/usr/bin/env bash
echo "ssh $*" >> "${FAKE_SSH_LOG:-/dev/null}"
shift
cd "$FAKE_SERVER_HOME" && bash -c "$*"
FAKE
chmod +x "$work/bin/ssh"
# A clone of the company's last commit, because the working tree here has the test's own edits.
git clone --quiet "$acme" "$work/acme-sync"
sync_to_server() { (cd "$work/acme-sync" && PATH="$work/bin:$PATH" FAKE_SERVER_HOME="$work/server-home" just server sync >/dev/null); }
git -C "$work/acme-sync" tag v2026.11.1
sync_to_server
[ "$(cat "$work/server-home/acme/RELEASE")" = 2026.11.1 ] || fail "sync of a release tag must write RELEASE 2026.11.1"
# Setup on a release tag (this laptop's just is the server's, so nothing is installed) ships it too.
rm -rf "$work/server-home/acme"
(cd "$work/acme-sync" && PATH="$work/bin:$PATH" FAKE_SERVER_HOME="$work/server-home" just server setup >/dev/null)
[ "$(cat "$work/server-home/acme/RELEASE")" = 2026.11.1 ] || fail "setup of a release tag must ship it and write RELEASE 2026.11.1"
# A ref that is not a release tag is refused before the server is touched: no ssh at all, and the
# files, DEPLOYED and RELEASE of the last release stay as they were. Setup refuses too, before it
# installs anything.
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
# Deploy refuses the same way, whichever app it names.
: > "$ssh_log"
if (cd "$work/acme-sync" && PATH="$work/bin:$PATH" FAKE_SSH_LOG="$ssh_log" FAKE_SERVER_HOME="$work/server-home" just server deploy api >/dev/null 2>&1); then
    fail "just server deploy shipped a commit that has no release tag"
fi
[ ! -s "$ssh_log" ] || fail "just server deploy touched the server before it refused: $(cat "$ssh_log")"

step "just images-release builds, labels, pushes, and cleans up the registry"
# The registry's package list for each image, as GitHub's API answers: two releases past the 5 kept,
# an untagged version, and for the ERP base three versions of which one is no kept image's.
ids_for() { printf '[%s]' "$1"; }
version_json() { printf '{"id":%s,"metadata":{"container":{"tags":%s}}}' "$1" "$2"; }
releases="$(version_json 11 '["2026.5.1"]'),$(version_json 12 '["2026.6.1"]'),$(version_json 13 '["2026.7.1"]'),$(version_json 14 '["2026.8.1"]'),$(version_json 15 '["2026.9.1"]'),$(version_json 16 '["2026.10.1"]'),$(version_json 17 '["2026.11.1"]'),$(version_json 18 '[]')"
current_base="base-$(hub/erpnext/base-inputs-hash.sh erpnext/apps.json | cut -c1-12)"
mkdir "$work/api"
ids_for "$releases" > "$work/api/acme-chatwoot.json"
ids_for "$releases" > "$work/api/acme-erpnext.json"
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

# A new release, with no image and no base in the registry.
: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" just images-release v2026.11.1 >/dev/null
# Hub Core's key pulls the Hub Core files images and logs out, then the company's key builds on
# those local copies and pushes: never both logins at once.
[ "$(logins)" = "login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|login ghcr.io --username hub-user --password-stdin token=hub-token|logout ghcr.io|login ghcr.io --username ci-user --password-stdin token=ci-token|logout ghcr.io|" ] \
    || fail "images-release logins: $(cat "$log")"
chatwoot_pull="$(line_of '^pull ghcr.io/lateef-khan/hub-chatwoot:0.0.1$')"
erp_pull="$(line_of '^pull ghcr.io/lateef-khan/hub-erp:0.0.1$')"
company_login="$(line_of '^login ghcr.io --username ci-user ')"
first_build="$(line_of '^build ')"
first_push="$(line_of '^push ')"
{ [ -n "$chatwoot_pull" ] && [ -n "$erp_pull" ] && [ -n "$company_login" ] && [ -n "$first_build" ] && [ -n "$first_push" ] \
    && [ "$chatwoot_pull" -lt "$company_login" ] && [ "$erp_pull" -lt "$company_login" ] \
    && [ "$company_login" -lt "$first_build" ] && [ "$first_build" -lt "$first_push" ]; } \
    || fail "images-release must pull hub-chatwoot and hub-erp with Hub Core's key, then log in as the company, then build and push: $(cat "$log")"
[ "$(count '^pull ghcr.io/lateef-khan/')" = 2 ] || fail "images-release pulls exactly hub-chatwoot and hub-erp: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/lateef-khan/hub-chatwoot:0.0.1" "$log" || fail "the pulled hub-chatwoot image is not removed from the machine: $(cat "$log")"
[ "$(count '^build ')" = 4 ] || fail "images-release must build Chatwoot, the ERP base, the ERP and the worker: $(cat "$log")"
chatwoot_build="$(grep -E '^build .*--tag ghcr.io/acme/acme-chatwoot:2026.11.1 ' "$log")"
erpnext_build="$(grep -E '^build .*--tag ghcr.io/acme/acme-erpnext:2026.11.1 ' "$log")"
for part in '--label org.opencontainers.image.version=2026.11.1' '--label org.opencontainers.image.revision=0123abc' \
    '--label org.opencontainers.image.source=https://github.example.test/acme/acme-stack' '--label hub-core.version=0.0.1' '--build-arg HUB_CORE_VERSION=0.0.1' \
    '--provenance=false' '--sbom=false'; do
    [[ "$chatwoot_build" == *"$part"* ]] || fail "the Chatwoot build lacks $part: $chatwoot_build"
    [[ "$erpnext_build" == *"$part"* ]] || fail "the ERP build lacks $part: $erpnext_build"
done
[[ "$erpnext_build" == *"--label hub-core.erpnext-base=$current_base"* ]] || fail "the ERP build does not label its base: $erpnext_build"
# The company's own app: build-image.sh, with the same labels, its folder as the context. The stock-image app api has no build.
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
[ "$(count '^push ')" = 4 ] || fail "images-release pushes exactly Chatwoot, the base, the ERP and the worker: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/acme/acme-worker:2026.11.1" "$log" || fail "the built worker image is not removed from the machine: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/acme/acme-chatwoot:2026.11.1" "$log" || fail "the built Chatwoot image is not removed from the machine: $(cat "$log")"
grep -q "^rmi --force .*ghcr.io/acme/acme-erpnext:2026.11.1" "$log" || fail "the built ERP image is not removed from the machine: $(cat "$log")"
# Registry clean-up: the 5 newest releases and this one stay (ids 13-17), the older ones go, the untagged version stays; the base no kept image uses goes.
for id in 11 12; do
    for image in acme-chatwoot acme-erpnext acme-worker; do
        grep -qF -- "--request DELETE https://api.github.com/orgs/acme/packages/container/$image/versions/$id" "$curl_log" || fail "version $id of $image is not deleted: $(cat "$curl_log")"
    done
done
grep -qF -- '--request DELETE https://api.github.com/orgs/acme/packages/container/acme-erpnext-frappe/versions/23' "$curl_log" || fail "the base no kept image uses is not deleted: $(cat "$curl_log")"
[ "$(grep -c -- '--request DELETE' "$curl_log")" = 7 ] || fail "images-release deletes exactly 7 versions: $(cat "$curl_log")"
grep -qF -- 'Authorization: Bearer ci-token' "$curl_log" || fail "the registry API is called without the token"

# The same tag again: every image is in the registry, so nothing is built or pushed.
: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" FAKE_DOCKER_IN_REGISTRY="ghcr.io/acme/acme-chatwoot:2026.11.1 ghcr.io/acme/acme-erpnext:2026.11.1 ghcr.io/acme/acme-worker:2026.11.1" just images-release 2026.11.1 >/dev/null
{ [ "$(count '^build ')" = 0 ] && [ "$(count '^push ')" = 0 ]; } || fail "a re-run of a release must change nothing in the registry: $(cat "$log")"

# A later release whose base is already in the registry: the base is pulled, not built or pushed. A user's packages use the users path.
: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" FAKE_API_USER=1 FAKE_DOCKER_HAVE_BASE=1 FAKE_DOCKER_IN_REGISTRY="$base" just images-release 2026.12.1 >/dev/null
grep -qxF "pull $base" "$log" || fail "the base in the registry is not pulled: $(cat "$log")"
{ [ "$(count '^build --no-cache ')" = 0 ] && ! grep -qxF "push $base" "$log"; } || fail "a base in the registry must not be built or pushed again: $(cat "$log")"
{ [ "$(count '^build ')" = 3 ] && [ "$(count '^push ')" = 3 ]; } || fail "a release builds and pushes Chatwoot, the ERP and the worker: $(cat "$log")"
grep -qF -- 'https://api.github.com/users/acme/packages/container/acme-chatwoot/versions' "$curl_log" || fail "a user's packages are not cleaned through /users: $(cat "$curl_log")"

# The company's Postgres layer: CI pulls hub-postgres with Hub Core's key before the company's login,
# then builds the layer on it at the pin and pushes it like the other company images.
# The Dockerfile takes ${HUB_CORE_VERSION} as it is: docker expands it, not the shell.
# shellcheck disable=SC2016
printf 'ARG HUB_CORE_VERSION\nFROM ghcr.io/lateef-khan/hub-postgres:${HUB_CORE_VERSION}\n' > postgres/Dockerfile
ids_for "$releases" > "$work/api/acme-postgres.json"
: > "$log"; : > "$curl_log"
env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" FAKE_DOCKER_IN_REGISTRY="ghcr.io/acme/acme-chatwoot:2026.11.1 ghcr.io/acme/acme-erpnext:2026.11.1 ghcr.io/acme/acme-worker:2026.11.1" just images-release 2026.11.1 >/dev/null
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

# Not a release: nothing runs.
: > "$log"
if env "${release_env[@]}" PATH="$work/bin:$PATH" FAKE_DOCKER_LOG="$log" just images-release latest 2>/dev/null; then fail "images-release accepted a version that is not dotted numbers"; fi
[ "$(count '^build ')" = 0 ] || fail "images-release built for a bad version: $(cat "$log")"

# A registry on another host: pushed, but no clean-up, because the clean-up uses GitHub's API.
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
expect_hash() { # expect_hash <same|different> <what changed>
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
sed -i 's/^# The one definition.*/# Another comment./; s/^base=.*/base=other/' "$hash_dir/build.sh"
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
commit "$acme" "the company's edits"
owned() { git ls-files | grep -v -e '^hub/' -e '^\.copier-answers\.yml$' | sort | xargs sha256sum; }
owned > "$work/owned-before"

step "The template as release v0.0.2: a hub file and a starter file change"
echo "Release v0.0.2." >> "$tpl/template/hub/README.md"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/justfile.jinja"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/brand/brand.env.jinja"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/{% if 'postgres' in apps %}postgres{% endif %}/justfile"
echo "# A line the v0.0.2 starter has." >> "$tpl/template/{% if 'chatwoot' in apps %}chatwoot{% endif %}/compose.override.yaml"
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

step "Agno runs with the ERP's public key, on the inside networks only"
# Agno signs in only a run note the ERP signed, so its start refuses without the ERP's public key, before
# any docker command, and names the key. `just secrets init` leaves it empty: `just erpnext setup` writes it.
# `down` still works, so a stack can stop it.
if output="$(just agno prod-up 2>&1)"; then fail "prod-up started Agno without the ERP's public key"; fi
[[ "$output" == *"AGNO_JWT_VERIFICATION_KEY in secrets/prod.env. The ERP's setup writes it first: just erpnext setup prod"* ]] \
    || fail "the refusal does not name AGNO_JWT_VERIFICATION_KEY: $output"
just agno _compose-check || fail "docker compose config for agno without its key"
agno_key="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGVycC1zaXRlLXB1YmxpYy1rZXktZm9yLXRoZS10ZXN0"
hub/secrets/set.sh prod AGNO_JWT_VERIFICATION_KEY "\"$agno_key\""
hub/secrets/set.sh prod AGNO_OTEL_ENDPOINT http://alloy-otlp:4318
printf '\n_agno:\n    {{prod}} config --format json | jq -c %s\n' \
    "'[.name, .services.agno.image, ([.networks[.services.agno.networks | keys[]].name] | sort), .services.agno.networks.edge.aliases, .services.agno.networks.\"ask-ai\".aliases, (.services.agno.ports // []), .services.agno.logging.options, (.services.agno.environment | [.JWT_VERIFICATION_KEY, .AGNO_DATABASE_URL, .OTEL_EXPORTER_OTLP_ENDPOINT])]'" >> agno/justfile
agno_url="$(grep -m1 '^AGNO_DATABASE_URL=' secrets/prod.env | cut -d= -f2-)"
# The image is at the pin, v0.0.2 since the bump above. The key reaches it whole, without the quotes.
expected='["acme-agno-prod","ghcr.io/lateef-khan/hub-agno:0.0.2",["acme-ask-ai","acme-db","acme-edge"],["agno"],["agno"],[],{"max-file":"3","max-size":"10m"},["'"$agno_key"'","'"$agno_url"'","http://alloy-otlp:4318"]]'
[ "$(just agno _agno)" = "$expected" ] || fail "Agno's production compose settings: $(just agno _agno)"
# `just postgres setup` makes Agno's role and database from its row, at the default dev URL.
grep -qxP 'AGNO_DATABASE_URL\tpostgres://agno:agno@postgres:5432/agno' postgres/databases.tsv \
    || fail "postgres/databases.tsv has no row for Agno: $(cat postgres/databases.tsv)"
# The start passes in exactly the ERP key of each agent `agent-keys` lists (a fake docker plays the image),
# and stops on a missing one and names it.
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
agno_keys() { PATH="$agno_bin:$PATH" FAKE_DOCKER_LOG="$work/agno.log" FAKE_AGNO_AGENT_KEYS="$1" just agno _agent-keys-file dev 2>&1; }
hub/secrets/set.sh dev ERPNEXT_AGENT_AUTH_MAIL_DRAFTER '"token m-key:m-secret"'
hub/secrets/set.sh dev ERPNEXT_AGENT_AUTH_OTHER '"token o-key:o-secret"'
if output="$(agno_keys $'mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\norder-reader ERPNEXT_AGENT_AUTH_ORDER_READER')"; then
    fail "the start went on without order-reader's ERP key"
fi
[[ "$output" == *"The agent order-reader sends its own key ERPNEXT_AGENT_AUTH_ORDER_READER, which is not set in secrets/dev.env"* ]] \
    || fail "the refusal does not name ERPNEXT_AGENT_AUTH_ORDER_READER: $output"
agno_keys 'mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER' >/dev/null || fail "the agent key file with mail-drafter's key"
grep -q -- '--profile tools run --rm -T tools python -m app.agent_keys' "$work/agno.log" \
    || fail "agent-keys must run the image's app.agent_keys in the tools service: $(cat "$work/agno.log")"
hub/secrets/set.sh dev AGNO_ERP_MCP_URL http://erp.example.test/api/v2/mcp
printf '\n_agno-agents:\n    {{dev}} --profile tools config --format json | jq -c %s\n' \
    "'[(.services.agno.environment | .ERPNEXT_AGENT_AUTH_MAIL_DRAFTER, .ERPNEXT_AGENT_AUTH_OTHER, .ERP_MCP_URL), (.services.agno, .services.tools | .volumes[0] | [(.source | endswith(\"/agno/agents\")), .target, .read_only]), .services.tools.network_mode]'" >> agno/justfile
expected='["token m-key:m-secret",null,"http://erp.example.test/api/v2/mcp",[true,"/srv/agno/agents",true],[true,"/srv/agno/agents",true],"none"]'
[ "$(just agno _agno-agents)" = "$expected" ] || fail "Agno's agents mount and ERP keys: $(just agno _agno-agents)"
for key in ERPNEXT_AGENT_AUTH_MAIL_DRAFTER ERPNEXT_AGENT_AUTH_OTHER; do
    hub/secrets/unset.sh dev "$key"
done
hub/secrets/set.sh dev AGNO_ERP_MCP_URL ""
rm -f -- agno/.agent-keys.secrets.env */.secrets.env

step "A stack with only the tunnel and monitoring"
small="$work/small"
mkdir "$small"
git -C "$small" init --quiet
# image_registry has no default: copier refuses without it, and refuses a URL.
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
for path in hub/postgres postgres hub/chatwoot chatwoot hub/erpnext erpnext hub/agno agno; do
    [ ! -e "$path" ] || fail "the small stack got $path, of an app it did not pick"
done
! grep -q '^CHATWOOT_' hub/secrets/hub.example.env || fail "the small stack's example has Chatwoot's keys"
! grep -q '^AGNO_' hub/secrets/hub.example.env || fail "the small stack's example has Agno's keys"
just --list >/dev/null
just --list cloudflared >/dev/null
# A stack with no Postgres has no backup to watch, so it gets every alert but that one.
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

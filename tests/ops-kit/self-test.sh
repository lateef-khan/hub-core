#!/usr/bin/env bash
# The ops kit's self-test (copier.yml and template/). It makes a company repo from the template with
# the sample answers in answers.yml, then checks what came out:
#
#   1. every justfile parses and evaluates (`just --list`, `just --evaluate`);
#   2. every script passes `bash -n` and shellcheck;
#   3. every compose file, dev and prod with the company's override, passes `docker compose config`
#      with sample secrets from `just secrets init`, also before the AI programs' keys are set, and
#      every Docker name carries STACK_NAME;
#   4. the ERPNext base hash changes with exactly its inputs;
#   5. the drift check passes, and fails on an edited or added hub file;
#   6. `just hub-core-bump` to a newer release rewrites hub/, moves the pin, and leaves every
#      company-owned file as the company left it; the version check fails on a part at another version;
#   7. a stack with only some of the apps gets only those.
#
# The template is this checkout's, uncommitted edits included, published as two releases (v0.0.1,
# then v0.0.2 with a changed hub file and a changed starter file) in a git repo of its own. Needs
# copier, just, docker (compose config only: no daemon work), shellcheck, jq and openssl.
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
grep -q '<HubCoreVersion>0.0.1</HubCoreVersion>' Directory.Build.props || fail "Directory.Build.props does not pin 0.0.1"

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
printf '\n# The company app.\nmod api\n' >> justfile
printf '\n# you fill\nAPI_TOKEN=\n' >> secrets/company.example.env
commit "$acme" "copier copy"

step "Every justfile parses and evaluates"
just --list >/dev/null
for module in secrets server postgres chatwoot erpnext open-webui cloudflared api; do
    just --list "$module" >/dev/null || fail "just --list $module"
done
for dir in secrets postgres chatwoot erpnext open-webui cloudflared api; do
    (cd "$dir" && just --evaluate >/dev/null) || fail "just --evaluate in $dir"
done
(cd hub/server && just --justfile server.just --evaluate >/dev/null) || fail "just --evaluate hub/server/server.just"
[ "$(just --evaluate STACK_NAME)" = acme ] || fail "STACK_NAME is not the answer"

step "Every script passes bash -n and shellcheck"
while IFS= read -r script; do
    bash -n "$script" || fail "bash -n $script"
done < <(git ls-files '*.sh')
git ls-files -z '*.sh' | xargs -0 shellcheck

step "oklch-hex.sh turns OKLCH into hex"
"$here/oklch-hex-test.sh"

step "just secrets init dev and prod, then tidy"
just secrets init dev >/dev/null
just secrets init prod >/dev/null
for env in dev prod; do
    for key in CHATWOOT_SECRET_KEY_BASE ERPNEXT_ENCRYPTION_KEY Auth__Erp__ClientSecret OPENWEBUI_TERMINAL_API_KEY; do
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
for app in postgres chatwoot erpnext; do
    printf '\n# The self-test.\n_compose-check:\n    {{dev}} config --quiet\n    {{prod}} config --quiet\n' >> "$app/justfile"
done
# Open WebUI's setup service waits for a profile and is checked too, and so is what `_up` starts.
printf '\n# The self-test.\n_compose-check:\n    {{dev}} --profile setup --profile terminal config --quiet\n    {{prod}} --profile setup --profile terminal config --quiet\n' >> open-webui/justfile
printf '\n_compose-base:\n    {{dev}} config --quiet open-webui hub-agents\n    {{prod}} config --quiet open-webui hub-agents\n' >> open-webui/justfile
for app in cloudflared api; do
    printf '\n# The self-test.\n_compose-check:\n    {{compose}} config --quiet\n' >> "$app/justfile"
done
printf 'services:\n  web:\n    environment:\n      ACME: "1"\n' >> chatwoot/compose.override.yaml
for app in postgres chatwoot erpnext open-webui cloudflared api; do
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
        Chatwoot__BaseUrl Chatwoot__AccountId Chatwoot__Admin__ApiAccessToken \
        Chatwoot__Bot__ApiAccessToken Chatwoot__Platform__PlatformToken Desk__PhoneInboxId \
        Auth__Erp__ApiKey Auth__Erp__ApiSecret; do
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
[ "$(just open-webui _terminal-links)" = "db,default,edge,terminal terminal-sample-key http://open-terminal:8000" ] \
    || fail "how Open WebUI and setup reach the terminal: $(just open-webui _terminal-links)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_ENABLED ""
[ "$(just open-webui _terminal-links)" = "db,default,edge,terminal  http://open-terminal:8000" ] \
    || fail "setup gets the terminal's key with the switch off: $(just open-webui _terminal-links)"
hub/secrets/set.sh prod OPENWEBUI_TERMINAL_API_KEY ""
# The hub program gets its keys under their own names. In dev, the local Chatwoot is reached on the
# shared network, and desk reaches ERPNext at the internal address when one is set.
printf '\n_programs:\n    {{dev}} config --format json | jq -r %s\n' \
    "'[.services.\"hub-agents\".environment.CHATWOOT_URL, .services.\"hub-agents\".environment.OPENWEBUI_HUB_TOKEN, .services.\"hub-agents\".environment.OPENWEBUI_WEBCHAT_WEBSITE_INBOX, .services.\"hub-agents\".environment.OPENWEBUI_CALLS_PHONE_INBOX_ID, .services.\"hub-agents\".environment.GOTO_CLIENT_ID, .services.\"hub-agents\".environment.OPENWEBUI_DESK_ERP_URL, .services.\"hub-agents\".environment.OPENWEBUI_DESK_ERP_API_KEY] | join(\" \")'" >> open-webui/justfile
hub/secrets/set.sh dev Chatwoot__BaseUrl http://localhost:53000
hub/secrets/set.sh dev Desk__WebsiteInboxId 7
hub/secrets/set.sh dev Desk__PhoneInboxId 8
hub/secrets/set.sh dev ERPNEXT_HOST_NAME http://erp.acme.localhost:53002
[ "$(just open-webui _programs)" = "http://chatwoot:3000 sample 7 8 sample http://erp.acme.localhost:53002 sample" ] \
    || fail "the programs' settings: $(just open-webui _programs)"
hub/secrets/set.sh dev OPENWEBUI_ERP_INTERNAL_URL http://erpnext:8080
hub/secrets/set.sh dev Chatwoot__BaseUrl https://desk.example.test
[ "$(just open-webui _programs)" = "https://desk.example.test sample 7 8 sample http://erpnext:8080 sample" ] \
    || fail "the programs' settings with a public Chatwoot and an internal ERPNext address: $(just open-webui _programs)"
# Chatwoot's worker sends the agent bot's webhooks, so it is on the shared network with hub-agents.
printf '\n_worker:\n    {{prod}} config --format json | jq -r %s\n' "'.services.worker.networks | keys | join(\" \")'" >> chatwoot/justfile
[ "$(just chatwoot _worker)" = "db default edge" ] || fail "the Chatwoot worker's networks: $(just chatwoot _worker)"
# The names carry STACK_NAME and nothing else, so a stack keeps its volumes and networks.
printf '\n_names:\n    {{prod}} config --format json | jq -r %s\n' \
    "'[.name, .services.postgres.container_name, .services.postgres.image, .volumes.data.name, .networks.db.name] | join(\" \")'" >> postgres/justfile
printf '\n_names:\n    {{prod}} config --format json | jq -r %s\n' \
    "'[.name, .services.web.image, .services.web.environment.ACME, .networks.edge.name, .networks.db.name] | join(\" \")'" >> chatwoot/justfile
[ "$(just postgres _names)" = "acme-postgres-prod acme-postgres acme-postgres:local acme-postgres-prod_data acme-db" ] \
    || fail "the production Postgres names: $(just postgres _names)"
[ "$(just chatwoot _names)" = "acme-chatwoot-prod acme-chatwoot:local 1 acme-edge acme-db" ] \
    || fail "the production Chatwoot names, with the override: $(just chatwoot _names)"
printf '\n_names:\n    {{prod}} --profile setup config --format json | jq -r %s\n' \
    "'[.name, .services.\"open-webui\".environment.STORAGE_PROVIDER, .services.\"open-webui\".image, .services.\"hub-agents\".image] | join(\" \")'" >> open-webui/justfile
# Open WebUI v0.12.3 stores uploads in S3 in prod; the programs are one image at the Hub Core release.
[ "$(just open-webui _names)" = "acme-open-webui-prod s3 ghcr.io/open-webui/open-webui:v0.12.3-slim ghcr.io/lateef-khan/hub-agents:0.0.1" ] \
    || fail "the production Open WebUI names: $(just open-webui _names)"
# How the Hub uses files and memories, and the two ports of the hub program with the address Open WebUI
# reaches its knowledge search at. Open WebUI v0.12.3 reads the first two only on a new database, so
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
    "'[.services.\"open-webui\".environment.ENABLE_OTEL, .services.\"open-webui\".environment.OTEL_EXPORTER_OTLP_ENDPOINT, .services.\"open-webui\".environment.OTEL_METRICS_EXPORTER_OTLP_ENDPOINT, .services.\"hub-agents\".environment.OTEL_EXPORTER_OTLP_ENDPOINT] | join(\" \")'" >> open-webui/justfile
hub/secrets/set.sh prod OPENWEBUI_OTEL_ENDPOINT https://otel.example.test/otlp
[ "$(just open-webui _otel)" = "true https://otel.example.test/otlp/v1/traces https://otel.example.test/otlp/v1/metrics https://otel.example.test/otlp" ] \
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
rm -f -- */.secrets.env

step "The ERPNext base hash changes with apps.json, FRAPPE_BRANCH and the frappe_docker pin only"
hash_dir="$work/hash"
reset_hash() { rm -rf "$hash_dir"; mkdir "$hash_dir"; cp erpnext/apps.json hub/erpnext/compose.yaml "$hash_dir/"; }
base_hash() { hub/erpnext/base-inputs-hash.sh "$hash_dir/apps.json" "$hash_dir/compose.yaml"; }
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
expect_hash different "an ERPNext tag in apps.json"
sed -i 's|crm"|crm2"|' "$hash_dir/apps.json"
expect_hash different "an app url in apps.json"
sed -i 's/^\(\s*FRAPPE_BRANCH:\s*\)\S*/\1v16.0.0/' "$hash_dir/compose.yaml"
expect_hash different "FRAPPE_BRANCH"
sed -i 's|\(frappe_docker.git#\)[0-9a-f]*|\10000000000000000000000000000000000000000|' "$hash_dir/compose.yaml"
expect_hash different "the frappe_docker pin"
sed -i 's/^name: .*/name: other/; s/^# The image is built.*/# Another comment./' "$hash_dir/compose.yaml"
expect_hash same "the project name and a comment in compose.yaml"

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
owned() { git ls-files | grep -v -e '^hub/' -e '^\.copier-answers\.yml$' -e '^Directory\.Build\.props$' | sort | xargs sha256sum; }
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
grep -q '<HubCoreVersion>0.0.2</HubCoreVersion>' Directory.Build.props || fail "the pin is not 0.0.2"
owned > "$work/owned-after"
diff "$work/owned-before" "$work/owned-after" || fail "the upgrade changed a company-owned file"
hub/ci/check-drift.sh

step "The version check fails when a part takes another version"
sed -i 's|<HubCoreVersion>0.0.2</HubCoreVersion>|<HubCoreVersion>0.0.1</HubCoreVersion>|' Directory.Build.props
if hub/ci/check-version.sh 2>/dev/null; then fail "the version check passed a pin that is not the ops kit's"; fi
git checkout --quiet -- Directory.Build.props
printf '{ "dependencies": { "@lateef-khan/hub-core-web": "0.0.1" } }\n' > package.json
if hub/ci/check-version.sh 2>/dev/null; then fail "the version check passed an npm package at another version"; fi
printf '{ "dependencies": { "@lateef-khan/hub-core-web": "file:../hub-core/web" } }\n' > package.json
hub/ci/check-version.sh >/dev/null
rm package.json
cp chatwoot/compose.override.yaml "$work/override"
printf 'services:\n  chatwoot:\n    build:\n      args:\n        HUB_CORE_VERSION: "0.0.1"\n' > chatwoot/compose.override.yaml
if hub/ci/check-version.sh 2>/dev/null; then fail "the version check passed a HUB_CORE_VERSION build arg at another version"; fi
echo 'build: (docker build "--build-arg" "HUB_CORE_VERSION=0.0.1" ".")' >> justfile
cp "$work/override" chatwoot/compose.override.yaml
if hub/ci/check-version.sh 2>/dev/null; then fail "the version check passed a --build-arg HUB_CORE_VERSION at another version"; fi
git checkout --quiet -- justfile

step "A stack with the tunnel only"
small="$work/small"
mkdir "$small"
git -C "$small" init --quiet
copier copy --quiet --defaults --vcs-ref v0.0.2 --data stack_name=small --data 'apps=["cloudflared"]' "$tpl" "$small"
cd "$small"
for path in hub/postgres postgres hub/chatwoot chatwoot hub/erpnext erpnext; do
    [ ! -e "$path" ] || fail "the small stack got $path, of an app it did not pick"
done
! grep -q '^CHATWOOT_' hub/secrets/hub.example.env || fail "the small stack's example has Chatwoot's keys"
just --list >/dev/null
just --list cloudflared >/dev/null

echo "The ops kit's self-test passed."

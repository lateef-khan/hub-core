# The secrets recipes. secrets/justfile imports this file: `just secrets <recipe>` from the repo
# root. secrets/<env>.env holds every key of every app, in the layout of two example files: the
# company's secrets/company.example.env, then Hub Core's hub/secrets/hub.example.env.
#
# The company's keys that `init` should generate go in the company's own `_init-company` recipe in
# secrets/justfile, which replaces the empty one below:
#
#   _init-company env:
#       ../hub/secrets/set.sh {{env}} MY_WEBHOOK_SECRET "$(openssl rand -hex 32)"

# List the recipes.
default:
    @just --list

# Make secrets/<env>.env from the example files and fill the values that are generated. Never overwrites.
init env="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    file="{{env}}.env"
    if [ -f "$file" ]; then
        echo "secrets/$file already exists; leaving it alone."
        exit 0
    fi
    umask 077
    { cat company.example.env; echo; cat ../hub/secrets/hub.example.env; } > "$file"
    # Only a key the example files list: a stack without that app has none.
    generate() {
        if grep -q "^$1=" "$file"; then
            ../hub/secrets/set.sh {{env}} "$1" "$2"
        fi
    }
    generate CHATWOOT_SECRET_KEY_BASE "$(openssl rand -hex 64)"
    generate CHATWOOT_REDIS_PASSWORD "$(openssl rand -hex 24)"
    generate ERPNEXT_DB_ROOT_PASSWORD "$(openssl rand -hex 24)"
    generate ERPNEXT_ADMIN_PASSWORD "$(openssl rand -hex 16)"
    generate ERPNEXT_ENCRYPTION_KEY "$(openssl rand -base64 32 | tr '+/' '-_')"
    generate OPENWEBUI_WEBUI_SECRET_KEY "$(openssl rand -hex 32)"
    # The two OAuth clients' secrets: `just erpnext front-door-setup` gives the same values to the clients.
    generate OPENWEBUI_OAUTH_CLIENT_SECRET "$(openssl rand -hex 24)"
    generate OPENWEBUI_DESK_CLIENT_SECRET "$(openssl rand -hex 24)"
    generate OPENWEBUI_CALLS_WEBHOOK_SECRET "$(openssl rand -hex 24)"
    # The bearer token a person's Claude sends to the GoTo call stats tools.
    generate OPENWEBUI_GOTO_CALL_STATS_TOKEN "$(openssl rand -hex 32)"
    generate OPENWEBUI_TERMINAL_API_KEY "$(openssl rand -hex 32)"
    generate OPENWEBUI_MS365_MAIL_API_KEY "$(openssl rand -hex 32)"
    # The secret of the ERP OAuth Client at ERPNEXT_HUB_URL; `just erpnext front-door-setup` gives it to the client.
    generate ERPNEXT_HUB_CLIENT_SECRET "$(openssl rand -hex 24)"
    if [ "{{env}}" = "prod" ]; then
        generate POSTGRES_SERVER_SUPERUSER_PASSWORD "$(openssl rand -hex 24)"
        generate POSTGRES_SERVER_BACKUP_CIPHER_PASS "$(openssl rand -base64 48)"
        generate CHATWOOT_DATABASE_URL "postgres://chatwoot:$(openssl rand -hex 24)@postgres:5432/chatwoot"
        generate OPENWEBUI_DATABASE_URL "postgres://openwebui:$(openssl rand -hex 24)@postgres:5432/openwebui"
        generate AGNO_DATABASE_URL "postgres://agno:$(openssl rand -hex 24)@postgres:5432/agno"
        generate OPENWEBUI_GOTO_CALL_STATS_DATABASE_URL "postgres://goto_call_stats:$(openssl rand -hex 24)@postgres:5432/goto_call_stats"
    fi
    just _init-company {{env}}
    echo "Wrote secrets/$file. Fill in the empty values you need."

# Rewrite secrets/<env>.env in the example files' layout. Keeps a backup as <env>.env.bak.
tidy env="dev":
    ../hub/secrets/tidy.sh {{env}}

# The company's generated keys. Empty here; the company's secrets/justfile replaces it.
_init-company env:
    @true

# The base of every app's justfile. An app's justfile imports it, directly or through a Hub Core
# app's file (hub/<app>/<app>.just), and runs its recipes in the app's own folder: `just <app>
# <recipe>` from the repo root, or `just <recipe>` inside the folder.
#
# One naming style for every app: a bare name (up, down, logs) is local dev, and prod-<name>
# (prod-up, prod-update, prod-down, prod-status, prod-logs) is production. An app that runs only in
# production has only the prod- names. The root stack recipes and hub/server/server.just call
# these names on every app.
#
# Set in the app's justfile, before its own recipes:
#   set allow-duplicate-recipes      so a recipe of its own replaces the shared one of that name
#   import '../hub/just/app.just'    or '../hub/<app>/<app>.just' for a Hub Core app
#
# The app's own justfile overrides a shared recipe by defining one of the same name, and adds
# settings to compose with compose.override.yaml in its folder, which every compose command reads
# when it is there.

import '../settings.just'

# Every compose command of an app starts with the secrets preamble: hub/secrets/export.sh writes
# the app's keys from secrets/<env>.env into .secrets.env, without the prefix, and compose reads
# that file. Compose runs in the app's folder, so relative paths in every compose file, Hub Core's
# too, are relative to the app's folder.
override := if path_exists(module_directory() / "compose.override.yaml") == "true" { " --file compose.override.yaml" } else { "" }

# List the recipes.
default:
    @just --list

# The network the tunnel shares with every app. No recipe deletes it.
_edge:
    @docker network inspect "$STACK_NAME-edge" >/dev/null 2>&1 || docker network create "$STACK_NAME-edge"

# The network only the ERP's backend and Agno share, so the Ask AI route reaches Agno and nothing on
# the edge network reaches the backend. The ERP's and Agno's recipes create it. No recipe deletes it.
_ask-ai-network:
    @docker network inspect "$STACK_NAME-ask-ai" >/dev/null 2>&1 || docker network create "$STACK_NAME-ask-ai"

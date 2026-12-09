#!/usr/bin/env bash
# Runs one command logged in to one registry host, then logs out again, so no token is left in
# ~/.docker/config.json. There are two hosts, and the command names one:
#
#   - --hub-core-only: Hub Core's, ghcr.io, with HUB_CORE_PACKAGES_USER and HUB_CORE_PACKAGES_TOKEN,
#     the company's one read-only key to Hub Core's packages. The Chatwoot and ERP image builds
#     copy Hub Core's files from the files-only images ghcr.io/lateef-khan/hub-chatwoot and hub-erp at
#     HUB_CORE_VERSION, `just open-webui prod-up`, `prod-update` and `agent-keys prod` pull the
#     private hub-agents and hub-open-webui images, `just agno prod-up`, `prod-update`, and
#     `agent-keys`, `check` and `test` with prod pull hub-agno, and `just postgres` pulls
#     hub-postgres. With HUB_CORE_LOCAL=1 the builds read the Hub Core checkout instead, so there is
#     no login.
#   - --company-only: the company's, the part of image_registry (HUB_IMAGE_REGISTRY) before the
#     first /, with IMAGES_REGISTRY_USER and IMAGES_REGISTRY_TOKEN. It is where the company's images
#     are pushed and pulled. Without both keys there is no login.
#
# Docker keeps one login per host, and both hosts can be ghcr.io. One host per command means each
# token only ever reads or writes its own packages. Keys are in secrets/<env>.env. A registry that
# needs a credential helper (AWS ECR, whose password lasts 12 hours) is not supported.
#
# A key that is not in secrets/<env>.env is read from the environment. CI has no secrets/ folder: the
# workflow puts the keys in the environment, and `ci` names an env file that does not exist.
#
#   hub/registry/with-registry.sh <dev|prod|ci> <--hub-core-only|--company-only> <command> [argument ...]
set -euo pipefail

usage="usage: with-registry.sh <dev|prod|ci> <--hub-core-only|--company-only> <command> [argument ...]"
env="${1:?$usage}"
host="${2:?$usage}"
shift 2

file="$(dirname "$0")/../../secrets/$env.env"
logged_in=""

value() {
    local found=""

    if [ -f "$file" ]; then
        found="$(grep -m1 "^$1=" "$file" | cut -d= -f2- || true)"
    fi

    printf '%s' "${found:-${!1:-}}"
}

login() { # login <host> <user> <token>
    printf '%s' "$3" | docker login "$1" --username "$2" --password-stdin >/dev/null
    logged_in="$1"
}

logout() {
    if [ -n "$logged_in" ]; then
        docker logout "$logged_in" >/dev/null
    fi
}
trap logout EXIT

case "$host" in
    --hub-core-only)
        if [ -z "${HUB_CORE_LOCAL:-}" ]; then
            user="$(value HUB_CORE_PACKAGES_USER)"
            token="$(value HUB_CORE_PACKAGES_TOKEN)"
            if [ -z "$user" ] || [ -z "$token" ]; then
                echo "Set HUB_CORE_PACKAGES_USER and HUB_CORE_PACKAGES_TOKEN in secrets/$env.env, or set HUB_CORE_LOCAL=1 to build from the Hub Core checkout." >&2
                exit 1
            fi
            login ghcr.io "$user" "$token"
        fi
        ;;
    --company-only)
        user="$(value IMAGES_REGISTRY_USER)"
        token="$(value IMAGES_REGISTRY_TOKEN)"
        if [ -n "$user" ] || [ -n "$token" ]; then
            if [ -z "$user" ] || [ -z "$token" ]; then
                echo "Set both IMAGES_REGISTRY_USER and IMAGES_REGISTRY_TOKEN in secrets/$env.env, or neither." >&2
                exit 1
            fi
            : "${HUB_IMAGE_REGISTRY:?run it through the recipes}"
            login "${HUB_IMAGE_REGISTRY%%/*}" "$user" "$token"
        fi
        ;;
    *)
        echo "$usage" >&2
        exit 1
        ;;
esac

"$@"

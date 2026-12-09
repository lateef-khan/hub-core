#!/usr/bin/env bash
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

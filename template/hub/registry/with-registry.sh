#!/usr/bin/env bash
# Runs one command logged in to each registry host it needs, then logs out again, so no token is
# left in ~/.docker/config.json. There are two hosts:
#
#   - Hub Core's, ghcr.io, with HUB_CORE_PACKAGES_USER and HUB_CORE_PACKAGES_TOKEN. The Chatwoot and
#     ERPNext image builds copy Hub Core's files from the files-only images
#     ghcr.io/lateef-khan/hub-desk and hub-erp at HUB_CORE_VERSION, and `just open-webui prod-up`
#     and `prod-update` pull the private hub-agents image. The login is the shared read:packages
#     token.
#   - The company's, the part of image_registry (HUB_IMAGE_REGISTRY) before the first /, with
#     IMAGES_REGISTRY_USER and IMAGES_REGISTRY_TOKEN. It is where the company's images are pushed
#     and pulled. Without both keys there is no login to that host.
#
# Docker keeps one login per host. When both hosts are the same, the company's keys replace Hub
# Core's, so that token must read both. Keys are in secrets/<env>.env. A registry that needs a
# credential helper (AWS ECR, whose password lasts 12 hours) is not supported.
#
# With HUB_CORE_LOCAL=1 the builds read the Hub Core checkout instead, so Hub Core's host gets no login.
# With --company-only, Hub Core's host gets no login either: a server that only pulls the company's
# images needs no Hub Core token.
#
# A key that is not in secrets/<env>.env is read from the environment. CI has no secrets/ folder: the
# workflow puts the keys in the environment, and `ci` names an env file that does not exist.
#
#   hub/registry/with-registry.sh <dev|prod|ci> [--company-only] <command> [argument ...]
set -euo pipefail

env="${1:?usage: with-registry.sh <dev|prod|ci> [--company-only] <command> [argument ...]}"
shift

company_only=""
if [ "${1:-}" = "--company-only" ]; then
    company_only=1
    shift
fi

hub_core_host=ghcr.io
file="$(dirname "$0")/../../secrets/$env.env"
hosts=()

value() {
    local found=""

    if [ -f "$file" ]; then
        found="$(grep -m1 "^$1=" "$file" | cut -d= -f2- || true)"
    fi

    printf '%s' "${found:-${!1:-}}"
}

login() { # login <host> <user> <token>
    printf '%s' "$3" | docker login "$1" --username "$2" --password-stdin >/dev/null

    case " ${hosts[*]-} " in
        *" $1 "*) ;;
        *) hosts+=("$1") ;;
    esac
}

logout() {
    for host in ${hosts[@]+"${hosts[@]}"}; do
        docker logout "$host" >/dev/null
    done
}
trap logout EXIT

if [ -z "${HUB_CORE_LOCAL:-}" ] && [ -z "$company_only" ]; then
    user="$(value HUB_CORE_PACKAGES_USER)"
    token="$(value HUB_CORE_PACKAGES_TOKEN)"
    if [ -z "$user" ] || [ -z "$token" ]; then
        echo "Set HUB_CORE_PACKAGES_USER and HUB_CORE_PACKAGES_TOKEN in secrets/$env.env, or set HUB_CORE_LOCAL=1 to build from the Hub Core checkout." >&2
        exit 1
    fi
    login "$hub_core_host" "$user" "$token"
fi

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

"$@"

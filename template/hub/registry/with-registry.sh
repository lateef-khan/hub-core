#!/usr/bin/env bash
# Runs one command logged in to ghcr.io, then logs out again, so the token is not left in
# ~/.docker/config.json. The image builds and pulls use it: the Chatwoot and ERPNext images copy Hub Core's
# files from the files-only images ghcr.io/lateef-khan/hub-desk and hub-erp at HUB_CORE_VERSION,
# `just open-webui prod-up` and `prod-update` pull the private hub-agents image, and a company app
# can pull its own image the same way. The login is the shared read:packages
# token, HUB_CORE_PACKAGES_USER and HUB_CORE_PACKAGES_TOKEN in secrets/<env>.env.
#
# With HUB_CORE_LOCAL=1 the builds read the Hub Core checkout instead, so nothing logs in.
#
#   hub/registry/with-registry.sh <dev|prod> <command> [argument ...]
set -euo pipefail

env="${1:?usage: with-registry.sh <dev|prod> <command> [argument ...]}"
shift

if [ -n "${HUB_CORE_LOCAL:-}" ]; then
    exec "$@"
fi

file="$(dirname "$0")/../../secrets/$env.env"
user="$(grep -m1 '^HUB_CORE_PACKAGES_USER=' "$file" | cut -d= -f2- || true)"
token="$(grep -m1 '^HUB_CORE_PACKAGES_TOKEN=' "$file" | cut -d= -f2- || true)"
if [ -z "$user" ] || [ -z "$token" ]; then
    echo "Set HUB_CORE_PACKAGES_USER and HUB_CORE_PACKAGES_TOKEN in secrets/$env.env, or set HUB_CORE_LOCAL=1 to build from the Hub Core checkout." >&2
    exit 1
fi
printf '%s' "$token" | docker login ghcr.io --username "$user" --password-stdin >/dev/null
trap 'docker logout ghcr.io >/dev/null' EXIT
"$@"

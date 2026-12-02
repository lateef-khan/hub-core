#!/usr/bin/env bash
# Prints one hash of everything build.sh bakes into the base image: the company's erpnext/apps.json,
# and the framework tag (FRAPPE_BRANCH) and pinned frappe_docker build context (FRAPPE_DOCKER_CONTEXT),
# both read from Hub Core's build.sh. Docker's build cache does not see a change in a build secret
# such as apps.json, so build.sh tags the base image with this hash and builds without the cache
# when that tag is missing.
#
#   hub/erpnext/base-inputs-hash.sh [apps.json] [build.sh]
set -euo pipefail

here="$(dirname "$0")"
apps="${1:-$here/../../erpnext/apps.json}"
build="${2:-$here/build.sh}"

branch="$(grep -oP '^FRAPPE_BRANCH="\K[^"]+' "$build" || true)"
context="$(grep -oP '^FRAPPE_DOCKER_CONTEXT="\Khttps://[^"]+' "$build" || true)"
if [ -z "$branch" ] || [ -z "$context" ]; then
    echo "$build has no FRAPPE_BRANCH or no frappe_docker https:// FRAPPE_DOCKER_CONTEXT." >&2
    exit 1
fi

{
    printf 'FRAPPE_BRANCH=%s\ncontext=%s\napps.json:\n' "$branch" "$context"
    cat "$apps"
} | sha256sum | cut -d' ' -f1

#!/usr/bin/env bash
# Prints one hash of everything the frappe-image service bakes into the base image: the company's
# erpnext/apps.json, and the Frappe tag (FRAPPE_BRANCH) and pinned frappe_docker build context, both
# read from Hub Core's compose.yaml. Docker's build cache does not see a change in a build secret
# such as apps.json, so the build labels the image with this hash and builds without the cache when
# the label differs.
#
#   hub/erpnext/base-inputs-hash.sh [apps.json] [compose.yaml]
set -euo pipefail

here="$(dirname "$0")"
apps="${1:-$here/../../erpnext/apps.json}"
compose="${2:-$here/compose.yaml}"

branch="$(grep -oP '^\s+FRAPPE_BRANCH:\s*\K\S+' "$compose" || true)"
context="$(grep -oP '^\s+context:\s*\Khttps://\S+' "$compose" || true)"
if [ -z "$branch" ] || [ -z "$context" ]; then
    echo "$compose has no FRAPPE_BRANCH or no frappe_docker https:// context." >&2
    exit 1
fi

{
    printf 'FRAPPE_BRANCH=%s\ncontext=%s\napps.json:\n' "$branch" "$context"
    cat "$apps"
} | sha256sum | cut -d' ' -f1

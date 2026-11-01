#!/usr/bin/env bash
# Prints the release tag of a ref, such as v2026.11.1, or stops with "No image for this ref. Cut a
# release tag." when the commit has none. The server only runs the images CI built for a release, so
# `just server setup` and `just server sync` ask this first, before they touch the server. A commit
# with more than one release tag gives the newest.
#
#   hub/server/release-tag.sh <ref>
set -euo pipefail

ref="${1:?usage: release-tag.sh <ref>}"
commit="$(git rev-parse --verify "$ref^{commit}")"
tag="$(git tag --points-at "$commit" | grep -E '^v[0-9]+(\.[0-9]+)+$' | sort -V | tail -1 || true)"

if [ -z "$tag" ]; then
    echo "No image for this ref. Cut a release tag." >&2
    exit 1
fi

echo "$tag"

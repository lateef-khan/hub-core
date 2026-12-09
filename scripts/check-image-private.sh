#!/usr/bin/env bash
set -euo pipefail

image="$1"
visibility="$(curl -fsSL \
  -H "Authorization: Bearer $GH_TOKEN" \
  -H "Accept: application/vnd.github+json" \
  "$GITHUB_API_URL/users/lateef-khan/packages/container/$image" | jq -r .visibility)"
echo "ghcr.io/lateef-khan/$image is $visibility"
test "$visibility" = private

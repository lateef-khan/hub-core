#!/usr/bin/env bash
# Fails when any part of the stack takes Hub Core at another version than _commit in
# .copier-answers.yml, the one pin. It checks for a hub-chatwoot, hub-erp or hub-postgres image with a
# fixed tag, and a HUB_CORE_VERSION build arg fixed to a version. The image builds take the pin itself
# (HUB_CORE_VERSION, hub/just/hub-files.just). `just hub-core-bump` moves it.
#
#   hub/ci/check-version.sh
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
pin="$(sed -n 's/^_commit: v//p' .copier-answers.yml)"
[ -n "$pin" ] || { echo ".copier-answers.yml has no _commit like v1.2.3, the one Hub Core pin." >&2; exit 1; }

failed=0
miss() { echo "version: $1" >&2; failed=1; }

# Hub Core's own files under hub/ name no version, so only the company's files are searched.
code=(':(exclude)hub/' '*Dockerfile*' '*.yaml' '*.yml' '*justfile' '*.just' '*.sh')

while IFS= read -r line; do
    miss "$line: a Hub Core image at another tag than $pin; use \${HUB_CORE_VERSION}."
done < <(git grep --untracked -nE 'ghcr\.io/lateef-khan/hub-(chatwoot|erp|postgres):[A-Za-z0-9]' -- "${code[@]}" | grep -vE "ghcr\.io/lateef-khan/hub-(chatwoot|erp|postgres):$pin([^0-9.]|$)" || true)

while IFS= read -r line; do
    miss "$line: HUB_CORE_VERSION fixed to another version than $pin; let the recipes pass the pin."
done < <(git grep --untracked -nE "HUB_CORE_VERSION[\"']?[[:space:]]*(:=|:-|[:=])[[:space:]]*[\"']?v?[0-9]" -- "${code[@]}" | grep -vE "HUB_CORE_VERSION[\"']?[[:space:]]*(:=|:-|[:=])[[:space:]]*[\"']?v?$pin([^0-9.]|$)" || true)

if [ "$failed" -ne 0 ]; then
    exit 1
fi
echo "Every part takes Hub Core $pin."

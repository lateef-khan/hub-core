#!/usr/bin/env bash
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
pin="$(sed -n 's/^_commit: v//p' .copier-answers.yml)"
[ -n "$pin" ] || { echo ".copier-answers.yml has no _commit like v1.2.3, the one Hub Core pin." >&2; exit 1; }

failed=0
miss() { echo "version: $1" >&2; failed=1; }

code=(':(exclude)hub/' '*Dockerfile*' '*.yaml' '*.yml' '*justfile' '*.just' '*.sh')

while IFS= read -r line; do
    miss "$line: a Hub Core image at another tag than $pin; use \${HUB_CORE_VERSION}."
done < <(git grep --untracked -nE 'ghcr\.io/lateef-khan/hub-(chatwoot|erp|postgres|agno):[A-Za-z0-9]' -- "${code[@]}" | grep -vE "ghcr\.io/lateef-khan/hub-(chatwoot|erp|postgres|agno):$pin([^0-9.]|$)" || true)

while IFS= read -r line; do
    miss "$line: HUB_CORE_VERSION fixed to another version than $pin; let the recipes pass the pin."
done < <(git grep --untracked -nE "HUB_CORE_VERSION[\"']?[[:space:]]*(:=|:-|[:=])[[:space:]]*[\"']?v?[0-9]" -- "${code[@]}" | grep -vE "HUB_CORE_VERSION[\"']?[[:space:]]*(:=|:-|[:=])[[:space:]]*[\"']?v?$pin([^0-9.]|$)" || true)

if [ "$failed" -ne 0 ]; then
    exit 1
fi
echo "Every part takes Hub Core $pin."

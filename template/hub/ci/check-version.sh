#!/usr/bin/env bash
# Fails when any part of the stack takes Hub Core at another version than _commit in
# .copier-answers.yml, the one pin. It checks for a hub-chatwoot or hub-postgres image with a fixed
# tag, a hub-erp image with any tag but ${HUB_ERP_VERSION}, and a HUB_CORE_VERSION or HUB_ERP_VERSION
# build arg fixed to a version. The image builds take the versions themselves (HUB_CORE_VERSION and
# HUB_ERP_VERSION, hub/just/hub-files.just). `just hub-core-bump` moves them.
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
done < <(git grep --untracked -nE 'ghcr\.io/lateef-khan/hub-(chatwoot|postgres):[A-Za-z0-9]' -- "${code[@]}" | grep -vE "ghcr\.io/lateef-khan/hub-(chatwoot|postgres):$pin([^0-9.]|$)" || true)

# hub-erp takes its own version, so a company file names no tag for it, not even the pin.
# ${HUB_CORE_VERSION} is the form before HUB_ERP_VERSION. It still passes for this release only.
while IFS= read -r line; do
    miss "$line: a hub-erp image at a fixed tag; use \${HUB_ERP_VERSION}."
done < <(git grep --untracked -nE 'ghcr\.io/lateef-khan/hub-erp:[A-Za-z0-9$]' -- "${code[@]}" | grep -vE 'ghcr\.io/lateef-khan/hub-erp:\$\{HUB_(ERP|CORE)_VERSION\}' || true)
while IFS= read -r line; do
    echo "version: $line: hub-erp at \${HUB_CORE_VERSION} still works in this release only; use \${HUB_ERP_VERSION}." >&2
done < <(git grep --untracked -nF "ghcr.io/lateef-khan/hub-erp:\${HUB_CORE_VERSION}" -- "${code[@]}" || true)

while IFS= read -r line; do
    miss "$line: a version fixed to another version than $pin; let the recipes pass it."
done < <(git grep --untracked -nE "HUB_(CORE|ERP)_VERSION[\"']?[[:space:]]*(:=|:-|[:=])[[:space:]]*[\"']?v?[0-9]" -- "${code[@]}" | grep -vE "HUB_(CORE|ERP)_VERSION[\"']?[[:space:]]*(:=|:-|[:=])[[:space:]]*[\"']?v?$pin([^0-9.]|$)" || true)

if [ "$failed" -ne 0 ]; then
    exit 1
fi
echo "Every part takes Hub Core $pin."

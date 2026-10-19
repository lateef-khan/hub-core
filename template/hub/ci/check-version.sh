#!/usr/bin/env bash
# Fails when any part of the stack takes Hub Core at another version than the one pin,
# HubCoreVersion in Directory.Build.props: the ops kit (_commit in .copier-answers.yml), a HubCore
# NuGet reference with a version of its own, the @lateef-khan/hub-core-web npm package (a file: link
# to a checkout is fine), a hub-desk or hub-erp image with a fixed tag, and a HUB_CORE_VERSION build
# arg fixed to a version. The image builds take the pin itself (HUB_CORE_VERSION,
# hub/just/hub-files.just). `just hub-core-bump` moves them all.
#
#   hub/ci/check-version.sh
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
pin="$(grep -oP '<HubCoreVersion>\K[^<]+' Directory.Build.props || true)"
[ -n "$pin" ] || { echo "Directory.Build.props has no <HubCoreVersion>, the one Hub Core pin." >&2; exit 1; }

failed=0
miss() { echo "version: $1" >&2; failed=1; }

commit="$(sed -n 's/^_commit: //p' .copier-answers.yml)"
[ "$commit" = "v$pin" ] || miss ".copier-answers.yml takes the ops kit at $commit, not v$pin. Run: just hub-core-bump $pin"

# Hub Core's own files under hub/ name no version, so only the company's files are searched.
code=(':(exclude)hub/' '*.csproj' '*.props' '*.targets' '*package.json' '*Dockerfile*' '*.yaml' '*.yml' '*justfile' '*.just' '*.sh')

while IFS= read -r line; do
    miss "$line: a HubCore package at another version than $pin; use \$(HubCoreVersion)."
done < <(git grep --untracked -nE '"HubCore[A-Za-z.]*"[^>]*Version="[^"$]' -- "${code[@]}" | grep -v "Version=\"$pin\"" || true)

while IFS= read -r line; do
    miss "$line: @lateef-khan/hub-core-web at another version than $pin."
done < <(git grep --untracked -nE '"@lateef-khan/hub-core-web": *"' -- "${code[@]}" | grep -vE "\"@lateef-khan/hub-core-web\": *\"(file:[^\"]*|[~^]?$pin)\"" || true)

while IFS= read -r line; do
    miss "$line: a Hub Core image at another tag than $pin; use \${HUB_CORE_VERSION}."
done < <(git grep --untracked -nE 'ghcr\.io/lateef-khan/hub-(desk|erp):[A-Za-z0-9]' -- "${code[@]}" | grep -vE "ghcr\.io/lateef-khan/hub-(desk|erp):$pin([^0-9.]|$)" || true)

while IFS= read -r line; do
    miss "$line: HUB_CORE_VERSION fixed to another version than $pin; let the recipes pass the pin."
done < <(git grep --untracked -nE "HUB_CORE_VERSION[\"']?[[:space:]]*(:=|:-|[:=])[[:space:]]*[\"']?v?[0-9]" -- "${code[@]}" | grep -vE "HUB_CORE_VERSION[\"']?[[:space:]]*(:=|:-|[:=])[[:space:]]*[\"']?v?$pin([^0-9.]|$)" || true)

if [ "$failed" -ne 0 ]; then
    exit 1
fi
echo "Every part takes Hub Core $pin."

#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
image="$(grep -oP '^agno\[[^]]*\]==\K\S+' "$root/agno-image/requirements.in" || true)"
pins="$(grep -oP '^\s*"agno(\[[^]]*\])?==\K[^"]+' "$root/erp-app/hub_erp/pyproject.toml" || true)"

if [ -z "$image" ]; then
    echo "No Agno pin in agno-image/requirements.in." >&2
    exit 1
fi

if [ -z "$pins" ]; then
    echo "No Agno pin in erp-app/hub_erp/pyproject.toml." >&2
    exit 1
fi

while read -r erp; do
    if [ "$image" != "$erp" ]; then
        echo "Agno is $image in agno-image/requirements.in and $erp in erp-app/hub_erp/pyproject.toml. Pin every Agno line to one version." >&2
        exit 1
    fi
done <<< "$pins"

echo "Agno pin: $image in both"

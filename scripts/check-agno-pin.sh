#!/usr/bin/env bash
# The ERP app calls the AgentOS with Agno's own client, so its Agno pin must be the image's (docs/agno/erp-client.md).
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
image="$(grep -oP '^agno\[[^]]*\]==\K\S+' "$root/agno-image/requirements.in")"
erp="$(grep -oP '^\s*"agno==\K[^"]+' "$root/erp-app/hub_erp/pyproject.toml")"

if [ "$image" != "$erp" ]; then
    echo "Agno is $image in agno-image/requirements.in and $erp in erp-app/hub_erp/pyproject.toml. Pin both to one version." >&2
    exit 1
fi

echo "Agno pin: $image in both"

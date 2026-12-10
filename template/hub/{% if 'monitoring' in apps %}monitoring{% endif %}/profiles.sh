#!/usr/bin/env bash
set -euo pipefail

profiles=()
if grep -qx 'SMART=true' .secrets.env 2>/dev/null; then
    profiles+=(--profile smart)
fi
echo "${profiles[@]}"

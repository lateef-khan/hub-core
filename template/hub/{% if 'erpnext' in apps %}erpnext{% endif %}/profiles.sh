#!/usr/bin/env bash
set -euo pipefail

if grep -qx 'OTEL_RECEIVER=true' .secrets.env 2>/dev/null; then
    if [ "${1:-}" = services ]; then
        echo otel
    else
        echo --profile otel
    fi
fi

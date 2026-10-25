#!/usr/bin/env bash
# Checks hub/chatwoot/oklch-hex.sh against two known answers: a sample brand blue (oklch(0.48 0.16 255.5) is #015bb5, proved
# in a browser) and white. Runs on the repo checkout.
#
#   tests/ops-kit/oklch-hex-test.sh
set -euo pipefail

repo="$(cd "$(dirname "$0")/../.." && pwd)"
script="$repo/template/hub/{% if 'chatwoot' in apps %}chatwoot{% endif %}/oklch-hex.sh"

expect() { # expect <oklch colour> <hex>
    local got
    got="$("$script" "$1")"
    if [ "$got" != "$2" ]; then
        echo "FAIL: $1 gave $got, expected $2" >&2
        exit 1
    fi
    echo "ok: $1 = $2"
}

expect "oklch(0.48 0.16 255.5)" "#015bb5"
expect "oklch(1 0 0)" "#ffffff"

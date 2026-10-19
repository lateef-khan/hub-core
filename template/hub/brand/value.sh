#!/usr/bin/env bash
# Prints one value from the company's brand/brand.env: hub/brand/value.sh BRAND_NAME. Read line by
# line, never sourced. Exits with an error when the key is missing or empty, so a typo cannot blank
# an app's name.
set -euo pipefail

key="${1:?usage: value.sh <KEY>}"
value="$(grep -m1 "^$key=" "$(dirname "$0")/../../brand/brand.env" | cut -d= -f2- | tr -d '\r' || true)"
if [ -z "$value" ]; then
    echo "$key is missing or empty in brand/brand.env." >&2
    exit 1
fi
printf '%s\n' "$value"

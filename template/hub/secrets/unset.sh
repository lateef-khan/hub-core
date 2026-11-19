#!/usr/bin/env bash
# Removes one key's line from secrets/<env>.env. A key the file does not have is no change.
#
#   hub/secrets/unset.sh <dev|prod> <KEY>
set -euo pipefail

file="$(dirname "$0")/../../secrets/$1.env" key="$2"

if [ ! -f "$file" ]; then
    echo "secrets/$1.env is missing. Run: just secrets init $1" >&2
    exit 1
fi

if grep -q "^$key=" "$file"; then
    umask 077
    KEY="$key" awk 'index($0, ENVIRON["KEY"] "=") != 1' "$file" > "$file.tmp"
    mv "$file.tmp" "$file"
fi

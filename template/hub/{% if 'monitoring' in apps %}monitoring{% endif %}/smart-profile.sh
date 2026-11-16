#!/usr/bin/env bash
# Prints `--profile smart` when .secrets.env (written by env.sh) has SMART=true, which is unless
# MONITORING_SMART is false. Prints nothing otherwise, and then compose leaves the SMART exporter out
# of every command. The justfile calls it after env.sh has written the file, in the app's folder.
#
#   hub/monitoring/smart-profile.sh
set -euo pipefail

if grep -qx 'SMART=true' .secrets.env 2>/dev/null; then
    echo --profile smart
fi

#!/usr/bin/env bash
# Prints the compose profiles that .secrets.env (written by env.sh) turns on: `--profile smart` when
# it has SMART=true, which is unless MONITORING_SMART is false, and `--profile otlp` when it has
# OTLP=true, which is when MONITORING_OTLP_RECEIVER is true. Compose leaves a service whose profile
# is not printed out of every command. The justfile calls it after env.sh has written the file, in
# the app's folder.
#
#   hub/monitoring/profiles.sh
set -euo pipefail

profiles=()
if grep -qx 'SMART=true' .secrets.env 2>/dev/null; then
    profiles+=(--profile smart)
fi
if grep -qx 'OTLP=true' .secrets.env 2>/dev/null; then
    profiles+=(--profile otlp)
fi
echo "${profiles[@]}"

#!/usr/bin/env bash
# Writes the monitoring app's .secrets.env from secrets/prod.env. Compose reads it for every command.
# It holds:
#   - OTEL_ENDPOINT, OTEL_USERNAME and OTEL_PASSWORD, the Grafana Cloud OTLP sign-in: the
#     MONITORING_OTEL_* keys, or Open WebUI's OPENWEBUI_OTEL_* when MONITORING_OTEL_ENDPOINT is empty,
#     so a stack that already sends telemetry turns monitoring on with no new key;
#   - DOCKER_ROOT, Docker's data folder when the daemon answers (`data-root` can move it from
#     /var/lib/docker), which Alloy mounts to read the containers;
#   - SMART=true and SMART_TARGETS, the SMART exporter's address for Alloy, unless MONITORING_SMART
#     is false; then SMART_TARGETS is [] and smart-profile.sh leaves the exporter out.
# The Grafana API token and the alert destinations are not in it: only `grafana-load` reads them.
#
#   hub/monitoring/env.sh <output file>
set -euo pipefail

out="${1:?usage: env.sh <output file>}"
here="$(cd "$(dirname "$0")" && pwd)"
file="$here/../../secrets/prod.env"

if [ ! -f "$file" ]; then
    echo "secrets/prod.env is missing. Run: just secrets init prod" >&2
    exit 1
fi

# The secrets file is not sourced: its values are not shell-quoted.
read_secret() {
    grep -m1 "^$1=" "$file" | cut -d= -f2- || true
}

prefix=MONITORING_OTEL_
if [ -z "$(read_secret MONITORING_OTEL_ENDPOINT)" ]; then
    prefix=OPENWEBUI_OTEL_
fi

umask 077
{
    echo "# Written by hub/monitoring/env.sh from secrets/prod.env. Edit that file, not this one."
    for name in ENDPOINT USERNAME PASSWORD; do
        value="$(read_secret "$prefix$name")"
        if [ -n "$value" ]; then
            printf 'OTEL_%s=%s\n' "$name" "$value"
        fi
    done
    docker_root="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || true)"
    if [ -n "$docker_root" ]; then
        printf 'DOCKER_ROOT=%s\n' "$docker_root"
    fi
    if [ "$(read_secret MONITORING_SMART)" != false ]; then
        echo 'SMART=true'
        echo 'SMART_TARGETS=[{"__address__":"127.0.0.1:9633"}]'
    fi
} > "$out"

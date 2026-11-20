#!/usr/bin/env bash
# Writes the monitoring app's .secrets.env from secrets/prod.env. Compose reads it for every command.
# It holds:
#   - OTEL_ENDPOINT, OTEL_USERNAME and OTEL_PASSWORD, the Grafana Cloud OTLP sign-in, from
#     MONITORING_OTEL_ENDPOINT, MONITORING_OTEL_USERNAME and MONITORING_OTEL_PASSWORD;
#   - DOCKER_ROOT, Docker's data folder when the daemon answers (`data-root` can move it from
#     /var/lib/docker), which Alloy mounts to read the containers;
#   - CONTAINERD_SOCKET, the socket of the containerd that Docker uses, when the daemon answers,
#     which Alloy mounts to find the containers' files with Docker's containerd image store;
#   - SMART=true and SMART_TARGETS, the SMART exporter's address for Alloy, unless MONITORING_SMART
#     is false; then SMART_TARGETS is [] and profiles.sh leaves the exporter out;
#   - OTLP=true when MONITORING_OTLP_RECEIVER is true, and then profiles.sh adds the apps' OTLP
#     receiver.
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

umask 077
{
    echo "# Written by hub/monitoring/env.sh from secrets/prod.env. Edit that file, not this one."
    for name in ENDPOINT USERNAME PASSWORD; do
        value="$(read_secret "MONITORING_OTEL_$name")"
        if [ -n "$value" ]; then
            printf 'OTEL_%s=%s\n' "$name" "$value"
        fi
    done
    docker_root="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || true)"
    if [ -n "$docker_root" ]; then
        printf 'DOCKER_ROOT=%s\n' "$docker_root"
    fi
    containerd_socket="$(docker info --format '{{.Containerd.Address}}' 2>/dev/null || true)"
    if [ -n "$containerd_socket" ]; then
        printf 'CONTAINERD_SOCKET=%s\n' "$containerd_socket"
    fi
    if [ "$(read_secret MONITORING_SMART)" != false ]; then
        echo 'SMART=true'
        echo 'SMART_TARGETS=[{"__address__":"127.0.0.1:9633"}]'
    fi
    if [ "$(read_secret MONITORING_OTLP_RECEIVER)" = true ]; then
        echo 'OTLP=true'
    fi
} > "$out"

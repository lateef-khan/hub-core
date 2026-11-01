#!/usr/bin/env bash
# Deletes this machine's old copies of one company image: every release tag beyond the newest <keep>,
# except an image a container uses (running or stopped). Other tags (such as `local`) and other
# images stay. Run it on the server after a good update, so the disk keeps the running release and a
# few older ones for a quick rollback.
#
#   hub/registry/prune-images.sh <image without tag> <keep>
#   hub/registry/prune-images.sh ghcr.io/acme/acme-erpnext 3
set -euo pipefail

repository="${1:?usage: prune-images.sh <image without tag> <keep>}"
keep="${2:?usage: prune-images.sh <image without tag> <keep>}"

case "$keep" in
    '' | *[!0-9]*)
        echo "keep must be a number: $keep" >&2
        exit 1
        ;;
esac

in_use="$(docker ps --all --format '{{.Image}}')"
position=0

# A release tag is dotted numbers (2026.11.1). Version order puts the newest first.
while IFS= read -r tag; do
    position=$((position + 1))

    if [ "$position" -le "$keep" ]; then
        continue
    fi

    if grep -qxF "$repository:$tag" <<<"$in_use"; then
        echo "Keeping $repository:$tag: a container uses it."
        continue
    fi

    echo "Removing $repository:$tag."
    docker rmi "$repository:$tag" >/dev/null || echo "Could not remove $repository:$tag." >&2
done < <(docker image ls "$repository" --format '{{.Tag}}' | grep -E '^[0-9]+(\.[0-9]+)+$' | sort -V -r || true)

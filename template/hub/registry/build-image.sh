#!/usr/bin/env bash
# The build of a company app whose image is one Dockerfile: the app's `_build-script` recipe runs it,
# in the app's folder, for a laptop (`just <app> up`) and for CI (`just images-release`). It runs plain
# `docker build`, so it needs no secrets and no compose file, and tags the image HUB_APP_IMAGE
# (hub/just/app-image.just). HUB_IMAGE_LABELS, a space-separated list of key=value, becomes the image's
# labels (`just images-release` sets them). Further arguments go to `docker build` as they are, before
# the context.
#
#   hub/registry/build-image.sh <context folder> [docker build argument ...]
#   ../hub/registry/build-image.sh asterisk --file asterisk/Dockerfile
set -euo pipefail

context="${1:?usage: build-image.sh <context folder> [docker build argument ...]}"
shift

: "${HUB_APP_IMAGE:?run it through the app recipes}"

# --provenance and --sbom are BuildKit features. Without the buildx plugin, docker falls back to the
# legacy builder, which fails with "unknown flag".
if ! docker buildx version >/dev/null 2>&1; then
    echo "The image build needs Docker's buildx plugin. Install it (Ubuntu: sudo apt install docker-buildx) and run it again." >&2
    exit 1
fi

labels=()
read -ra label_list <<<"${HUB_IMAGE_LABELS:-}"
for label in ${label_list[@]+"${label_list[@]}"}; do
    labels+=(--label "$label")
done

docker build \
    ${labels[@]+"${labels[@]}"} \
    --provenance=false \
    --sbom=false \
    --tag "$HUB_APP_IMAGE" \
    "$@" \
    "$context"

#!/usr/bin/env bash
# The one definition of the Chatwoot image build, used by local dev and by CI. It runs plain
# `docker build`, so it needs no secrets and no compose file. The image is the company's
# chatwoot/Dockerfile: stock Chatwoot, Hub Core's Desk files, and the brand.
#
# The recipes run it in chatwoot/, with the settings of hub/settings.just and the Hub Core pin of
# hub/just/hub-files.just in the environment, logged in to ghcr.io for Hub Core's Desk files
# (hub/registry/with-registry.sh). HUB_IMAGE_LABELS, a space-separated list of key=value, becomes the
# image's labels (`just images-release` sets them).
#
#   hub/chatwoot/build.sh
set -euo pipefail

: "${HUB_APP_IMAGE:?run it through the chatwoot recipes}"

# --build-context and --secret are BuildKit features. Without the buildx plugin, docker falls back to
# the legacy builder, which fails with "unknown flag".
if ! docker buildx version >/dev/null 2>&1; then
    echo "The image build needs Docker's buildx plugin. Install it (Ubuntu: sudo apt install docker-buildx) and run it again." >&2
    exit 1
fi

labels=()
read -ra label_list <<<"${HUB_IMAGE_LABELS:-}"
for label in ${label_list[@]+"${label_list[@]}"}; do
    labels+=(--label "$label")
done

# brand is the repo's brand/ folder: the Dockerfile copies logos/ and reads brand.env from it.
# hub-core is Hub Core's chatwoot-image folder, read only when HUB_CHATWOOT_SOURCE is local
# (HUB_CORE_LOCAL=1). Otherwise the Dockerfile never reads it; `.` is a path that always exists,
# because docker fails on a context path that does not.
docker build \
    ${labels[@]+"${labels[@]}"} \
    --build-context brand=../brand \
    --build-context "hub-core=${HUB_CORE_CHATWOOT_DIR:-.}" \
    --build-arg "HUB_CORE_VERSION=${HUB_CORE_VERSION:-unset}" \
    --build-arg "HUB_CHATWOOT_SOURCE=${HUB_CORE_SOURCE:-registry}" \
    --provenance=false \
    --sbom=false \
    --tag "$HUB_APP_IMAGE" \
    .

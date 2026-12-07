#!/usr/bin/env bash
# The one definition of the ERP image build, used by local dev and by CI. It runs plain
# `docker build`, so it needs no secrets and no compose file. First frappe_docker's base image
# (the framework and the apps in erpnext/apps.json), then the company's image on top (erpnext/image/).
#
# Docker's build cache does not see a change in apps.json (a build secret). So the base image is
# tagged with the hash of its inputs (base-inputs-hash.sh): when that tag is missing, the base is
# built without the cache, and the build after it finds its layers in the cache.
#
# The recipes run it in erpnext/, with the settings of hub/settings.just and the Hub Core and hub_erp
# versions of hub/just/hub-files.just in the environment, logged in to ghcr.io for Hub Core's hub_erp files
# (hub/registry/with-registry.sh). HUB_IMAGE_LABELS, a space-separated list of key=value, becomes the
# labels of the company's image (`just images-release` sets them).
#
#   hub/erpnext/build.sh
set -euo pipefail

# The framework release Hub Core's hub_erp is tested on. Keep the ERP tag in the company's
# apps.json on the same minor release.
FRAPPE_BRANCH="v16.54.0"
# Pinned frappe_docker commit. Its Containerfile installs the framework, then every app in apps.json.
FRAPPE_DOCKER_CONTEXT="https://github.com/frappe/frappe_docker.git#71a9a3d6dd0ffdba47bb08a2e0817fa217cf643c"
# The hub_erp release the company's image copies (ghcr.io/lateef-khan/hub-erp:<version>). Blank means the
# Hub Core version: each Hub Core release ships the hub_erp at its own version.
HUB_ERP_VERSION="${HUB_ERP_VERSION:-${HUB_CORE_VERSION:-unset}}"

: "${STACK_NAME:?run it through the erpnext recipes}" "${HUB_IMAGE_REGISTRY:?run it through the erpnext recipes}"
: "${HUB_APP_IMAGE:?run it through the erpnext recipes}" "${BASE_INPUTS_HASH:?run it through the erpnext recipes}"

# --build-context and --secret are BuildKit features. Without the buildx plugin, docker falls back to
# the legacy builder, which fails with "unknown flag".
if ! docker buildx version >/dev/null 2>&1; then
    echo "The image build needs Docker's buildx plugin. Install it (Ubuntu: sudo apt install docker-buildx) and run it again." >&2
    exit 1
fi

base="$HUB_IMAGE_REGISTRY/$STACK_NAME-erpnext-frappe:base-${BASE_INPUTS_HASH:0:12}"

if ! docker image inspect "$base" >/dev/null 2>&1; then
    echo "There is no base image for these inputs yet (apps.json, FRAPPE_BRANCH or the frappe_docker pin changed). Building it without the cache: 15-30 minutes."
    docker build \
        --no-cache \
        --provenance=false \
        --sbom=false \
        --file images/custom/Containerfile \
        --build-arg "FRAPPE_BRANCH=$FRAPPE_BRANCH" \
        --secret id=apps_json,src=apps.json \
        --tag "$base" \
        "$FRAPPE_DOCKER_CONTEXT"
fi

labels=()
read -ra label_list <<<"${HUB_IMAGE_LABELS:-}"
for label in ${label_list[@]+"${label_list[@]}"}; do
    labels+=(--label "$label")
done

# HUB_CORE_VERSION is for a company Dockerfile that still takes hub-erp at the Hub Core version.
# hub-core is Hub Core's erp-app folder, read only when HUB_ERP_SOURCE is local (HUB_CORE_LOCAL=1).
# Otherwise the Dockerfile never reads it; `.` is a path that always exists, because docker fails
# on a context path that does not. hub-erpnext is the nginx files of hub/erpnext/.
docker build \
    ${labels[@]+"${labels[@]}"} \
    --build-context "frappe=docker-image://$base" \
    --build-context "hub-core=${HUB_CORE_ERP_DIR:-.}" \
    --build-context hub-erpnext=../hub/erpnext \
    --build-arg "HUB_ERP_VERSION=$HUB_ERP_VERSION" \
    --build-arg "HUB_CORE_VERSION=${HUB_CORE_VERSION:-unset}" \
    --build-arg "HUB_ERP_SOURCE=${HUB_CORE_SOURCE:-registry}" \
    --provenance=false \
    --sbom=false \
    --tag "$HUB_APP_IMAGE" \
    image

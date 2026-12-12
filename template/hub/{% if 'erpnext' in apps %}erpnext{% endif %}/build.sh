#!/usr/bin/env bash
set -euo pipefail

FRAPPE_BRANCH="v16.54.0"
FRAPPE_DOCKER_CONTEXT="https://github.com/frappe/frappe_docker.git#71a9a3d6dd0ffdba47bb08a2e0817fa217cf643c"

: "${STACK_NAME:?run it through the erpnext recipes}" "${HUB_IMAGE_REGISTRY:?run it through the erpnext recipes}"
: "${HUB_APP_IMAGE:?run it through the erpnext recipes}" "${BASE_INPUTS_HASH:?run it through the erpnext recipes}"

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

docker build \
    ${labels[@]+"${labels[@]}"} \
    --build-context "frappe=docker-image://$base" \
    --build-context "hub-core=${HUB_CORE_ERP_DIR:-.}" \
    --build-context hub-erpnext=../hub/erpnext \
    --build-arg "HUB_CORE_VERSION=${HUB_CORE_VERSION:-unset}" \
    --build-arg "HUB_ERP_SOURCE=${HUB_CORE_SOURCE:-registry}" \
    --provenance=false \
    --sbom=false \
    --tag "$HUB_APP_IMAGE" \
    image

if [ -f ../hub/erpnext/agno/compose.yaml ]; then
    : "${HUB_AGNO_IMAGE:?run it through the erpnext recipes}" "${HUB_ERP_APPS:?run it through the erpnext recipes}"
    if [ ! -f agno/Dockerfile ]; then
        echo "The stack runs Agno, but erpnext/agno/Dockerfile is missing. Copier writes it once, then it is the company's file: Hub Core's docs/erp-app/upgrading.md has the starter." >&2
        exit 1
    fi
    if [ "${HUB_CORE_SOURCE:-registry}" = local ]; then
        docker build --provenance=false --sbom=false \
            --tag "ghcr.io/lateef-khan/hub-agno:${HUB_CORE_VERSION:?run it through the erpnext recipes}" \
            "${HUB_CORE_AGNO_DIR:?run it through the erpnext recipes}"
    fi
    docker build \
        ${labels[@]+"${labels[@]}"} \
        --build-context "erp=docker-image://$HUB_APP_IMAGE" \
        --build-arg "HUB_CORE_VERSION=${HUB_CORE_VERSION:-unset}" \
        --build-arg "HUB_ERP_APPS=$HUB_ERP_APPS" \
        --provenance=false \
        --sbom=false \
        --file agno/Dockerfile \
        --tag "$HUB_AGNO_IMAGE" \
        agno
fi

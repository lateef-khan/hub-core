#!/usr/bin/env bash
# Builds the ERPNext images: first frappe_docker's base image (frappe-image), then the company's
# image on top. Docker's build cache does not see a change in apps.json (a build secret), so the
# base image is labelled with the hash of its inputs (base-inputs-hash.sh): when the label is not
# the current hash, or the image is missing, the base is built without the cache first. The build
# after it then finds its layers in the cache. The erpnext recipes run it in erpnext/, logged in to
# ghcr.io for Hub Core's hub_erp files (hub/registry/with-registry.sh).
#
#   hub/erpnext/build.sh <docker compose command>
set -euo pipefail

compose="${1:?usage: build.sh <docker compose command>}"
: "${STACK_NAME:?run it through the erpnext recipes}" "${BASE_INPUTS_HASH:?run it through the erpnext recipes}"

have="$(docker image inspect --format "{{index .Config.Labels \"$STACK_NAME.base-inputs\"}}" "$STACK_NAME-erpnext-frappe:local" 2>/dev/null || true)"
if [ "$have" != "$BASE_INPUTS_HASH" ]; then
    echo "The base image is out of date (apps.json, FRAPPE_BRANCH or the frappe_docker pin changed). Building it without the cache: 15-30 minutes."
    bash -c "$compose build --no-cache frappe-image"
fi
bash -c "$compose build"

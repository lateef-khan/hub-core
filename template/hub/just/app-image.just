# What an app needs when CI builds its image and the server only pulls it: Chatwoot and ERPNext, and
# any app of the company with an image of its own (hub/README.md, "Add an image to a company app").
# The app's justfile imports this file after app.just and sets nothing: the app is the name of its folder.
# `just images-release` builds the image of every app that imports it, by running the app's
# `_build-script` recipe.
#
# Which image the app's containers run:
#   - <image_registry>/<stack>-<app>:<release> on the server, where RELEASE (written by
#     `just server sync`, which ships only a release tag) names the release.
#   - <image_registry>/<stack>-<app>:<HUB_IMAGE_TAG> when HUB_IMAGE_TAG is set: CI sets it to the
#     release it builds.
#   - <image_registry>/<stack>-<app>:local on a laptop, which builds it (`just <app> up`).

app_name := file_name(module_directory())

# The repo's RELEASE file is on the server only, written by `just server sync`. It is missing on a
# laptop, and on a server that no release was shipped to.
release := trim(shell('cat "$1" 2>/dev/null || true', module_directory() / "../RELEASE"))
image_tag := env("HUB_IMAGE_TAG", if release == "" { "local" } else { release })

# The one image name compose.yaml takes.
export HUB_APP_IMAGE := HUB_IMAGE_REGISTRY + "/" + STACK_NAME + "-" + app_name + ":" + image_tag

# The server never builds: it downloads the release's image. It logs in to the company's registry
# only, because the image already holds Hub Core's files.
_pull:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "{{image_tag}}" = local ]; then
        echo "No image for this ref. Cut a release tag." >&2
        exit 1
    fi
    ../hub/registry/with-registry.sh prod --company-only docker pull "$HUB_APP_IMAGE"

# Delete the server's old images of this app: past the newest image_keep releases, and not in use.
_prune-images:
    ../hub/registry/prune-images.sh "$HUB_IMAGE_REGISTRY/$STACK_NAME-{{app_name}}" "$HUB_IMAGE_KEEP"

# CI's recipe for the company's images: build one release, publish it, and clean up the registry.
# hub/just/stack.just imports this file, so the root justfile has it: `just images-release 2026.11.1`.
# The company's deploy.yml runs it when a release tag such as v2026.11.1 is pushed. Nothing else
# builds an image for the server: the server only pulls (hub/README.md, "The images"). It builds the
# image of every app that imports hub/just/app-image.just: Hub Core's Chatwoot and the ERP, and each
# app of the company that adds one (hub/README.md, "Add an image to a company app").

import '../settings.just'

# How many releases of each image the registry keeps.
registry_keep := "5"

# A release is dotted numbers: tag v2026.11.1 is release 2026.11.1.
release_pattern := '^[0-9]+(\.[0-9]+)+$'

# Build, label, and push every company image as <image_registry>/<stack>-<app>:<version>. Two logins,
# one after the other, because Docker keeps one login per host: first Hub Core's read-only key pulls
# the Hub Core files images the builds copy from, then the company's key builds on those local
# copies, pushes, and cleans up. The key names are in hub/registry/with-registry.sh: CI has no
# secrets/ folder, so it takes them from the environment.
# Build and publish the images of release <version> (the tag without its v), then drop old ones.
images-release version:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"

    version="{{version}}"
    version="${version#v}"
    release_pattern='{{release_pattern}}'
    if ! [[ "$version" =~ $release_pattern ]]; then
        echo "A release is dotted numbers, such as 2026.11.1 (tag v2026.11.1). Got: $version" >&2
        exit 1
    fi

    # The Hub Core images the builds start from: hub-chatwoot for Chatwoot, hub-erp for the ERP (at
    # HUB_ERP_VERSION, hub/just/hub-files.just), and hub-postgres for the company's Postgres layer.
    hub_core_version="$(sed -n 's/^_commit: v//p' .copier-answers.yml)"
    image_apps="$(just _image-apps)"
    hub_core_images=()
    for app in $image_apps; do
        case "$app" in
            chatwoot) hub_core_images+=("ghcr.io/lateef-khan/hub-chatwoot:$hub_core_version") ;;
            erpnext) hub_core_images+=("ghcr.io/lateef-khan/hub-erp:$(cd erpnext && just --evaluate HUB_ERP_VERSION)") ;;
            postgres) hub_core_images+=("ghcr.io/lateef-khan/hub-postgres:$hub_core_version") ;;
        esac
    done

    remove_hub_core_images() {
        if [ "${#hub_core_images[@]}" -gt 0 ]; then
            docker rmi --force "${hub_core_images[@]}" >/dev/null 2>&1 || true
        fi
    }
    trap remove_hub_core_images EXIT

    for image in ${hub_core_images[@]+"${hub_core_images[@]}"}; do
        hub/registry/with-registry.sh ci --hub-core-only docker pull "$image"
    done
    hub/registry/with-registry.sh ci --company-only just _images-release "$version"

# An app has an image of its own when its justfile imports hub/just/app-image.just, which defines
# HUB_APP_IMAGE. Hub Core's Chatwoot and the ERP do, and so can any app of the company. An app that
# also sets app_builds builds only when it is true: Postgres, when the company adds postgres/Dockerfile.
_image-apps:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"
    for app in {{stack_apps}}; do
        assignments="$(cd "$app" && just --dump --dump-format json | jq -c '.assignments')"
        if ! jq --exit-status 'has("HUB_APP_IMAGE")' <<<"$assignments" >/dev/null; then
            continue
        fi
        if jq --exit-status 'has("app_builds")' <<<"$assignments" >/dev/null && [ "$(cd "$app" && just --evaluate app_builds)" != true ]; then
            continue
        fi
        echo "$app"
    done

# The ERP base image is tagged with the hash of its inputs, not with the release: it is reused
# from the registry when it is there, and pushed when this run had to build it. An image whose tag
# is already in the registry is skipped, so a re-run of a tag never changes a release. Each image
# the run built or pulled is removed from this machine at the end, because CI runners are shared.
# A kept image is one of the newest registry_keep releases, or the release just built. The clean-up
# works through GitHub's package API, so it runs only for a ghcr.io registry.
_images-release version:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"

    version="{{version}}"
    release_pattern='{{release_pattern}}'

    image_apps="$(just _image-apps)"
    apps=()
    for app in $image_apps; do
        apps+=("$app")
    done
    if [ "${#apps[@]}" -eq 0 ]; then
        echo "No app of this stack has an image to build."
        exit 0
    fi

    hub_core_version="$(sed -n 's/^_commit: v//p' .copier-answers.yml)"
    revision="${GITHUB_SHA:-$(git rev-parse HEAD)}"
    labels="org.opencontainers.image.version=$version org.opencontainers.image.revision=$revision hub-core.version=$hub_core_version"
    # The source label links a GHCR package to the repo that built it.
    if [ -n "${GITHUB_SERVER_URL:-}" ] && [ -n "${GITHUB_REPOSITORY:-}" ]; then
        labels="$labels org.opencontainers.image.source=$GITHUB_SERVER_URL/$GITHUB_REPOSITORY"
    fi

    in_registry() {
        docker buildx imagetools inspect "$1" >/dev/null 2>&1
    }

    built=()
    remove_built() {
        if [ "${#built[@]}" -gt 0 ]; then
            docker rmi --force "${built[@]}" >/dev/null 2>&1 || true
        fi
    }
    trap remove_built EXIT

    base_tag=""
    for app in "${apps[@]}"; do
        echo "== $app"
        image="$(cd "$app" && HUB_IMAGE_TAG="$version" just --evaluate HUB_APP_IMAGE)"

        if in_registry "$image"; then
            echo "$image is already in the registry. Skipping it."
            continue
        fi

        app_labels="$labels"
        base=""
        base_is_new=""
        if [ "$app" = erpnext ]; then
            inputs_hash="$(cd erpnext && just --evaluate BASE_INPUTS_HASH)"
            base_tag="base-${inputs_hash:0:12}"
            base="$HUB_IMAGE_REGISTRY/$STACK_NAME-erpnext-frappe:$base_tag"
            app_labels="$app_labels hub-core.erpnext-base=$base_tag"

            if in_registry "$base"; then
                docker pull "$base"
            else
                base_is_new=1
            fi
            built+=("$base")
        fi

        HUB_IMAGE_TAG="$version" HUB_IMAGE_LABELS="$app_labels" just "$app" _build-script
        built+=("$image")

        if [ -n "$base_is_new" ]; then
            docker push "$base"
        fi
        docker push "$image"
    done

    registry_host="${HUB_IMAGE_REGISTRY%%/*}"
    if [ "$registry_host" != ghcr.io ]; then
        echo "Old versions are removed only from ghcr.io. Remove old versions of $HUB_IMAGE_REGISTRY by hand."
        exit 0
    fi

    : "${IMAGES_REGISTRY_TOKEN:?IMAGES_REGISTRY_TOKEN must be set to clean up the registry}"
    api_url="${GITHUB_API_URL:-https://api.github.com}"
    path="${HUB_IMAGE_REGISTRY#ghcr.io/}"
    owner="${path%%/*}"
    subpath=""
    if [ "$path" != "$owner" ]; then
        subpath="${path#"$owner"/}/"
    fi

    api() {
        curl --silent --show-error --fail-with-body \
            --header "Authorization: Bearer $IMAGES_REGISTRY_TOKEN" \
            --header 'Accept: application/vnd.github+json' \
            --header 'X-GitHub-Api-Version: 2022-11-28' "$@"
    }

    # An organisation's packages and a user's are under different paths.
    owner_kind=orgs
    if ! api "$api_url/orgs/$owner" >/dev/null 2>&1; then
        owner_kind=users
    fi

    package_url() {
        local name="$subpath$1"
        printf '%s/%s/%s/packages/container/%s/versions' "$api_url" "$owner_kind" "$owner" "${name//\//%2F}"
    }

    versions_of() {
        local page=1 batch all='[]'
        while :; do
            batch="$(api "$(package_url "$1")?per_page=100&page=$page")"
            all="$(jq -c --argjson batch "$batch" '. + $batch' <<<"$all")"
            if [ "$(jq length <<<"$batch")" -lt 100 ]; then
                break
            fi
            page=$((page + 1))
        done
        printf '%s' "$all"
    }

    # clean_up <package> <newest to keep> <managed tag regex> <more tags to keep, as a JSON array>
    # Deletes the stale versions, and sets kept_tags to the managed tags that stay.
    clean_up() {
        local plan id
        plan="$(versions_of "$1" | jq -c --argjson count "$2" --arg managed "$3" --argjson keep "$4" -f hub/registry/stale-versions.jq)"
        for id in $(jq -r '.delete[]' <<<"$plan"); do
            echo "Deleting a stale version of $1 (id $id)."
            api --request DELETE "$(package_url "$1")/$id" >/dev/null
        done
        kept_tags="$(jq -c '.keep' <<<"$plan")"
    }

    base_of() {
        docker buildx imagetools inspect --format '{{ '{{json .Image}}' }}' "$1" \
            | jq -r '.config.Labels["hub-core.erpnext-base"] // empty'
    }

    for app in "${apps[@]}"; do
        clean_up "$STACK_NAME-$app" "{{registry_keep}}" "$release_pattern" "$(jq -cn --arg tag "$version" '[$tag]')"

        if [ "$app" = erpnext ]; then
            bases=()
            for tag in $(jq -r '.[]' <<<"$kept_tags"); do
                bases+=("$(base_of "$HUB_IMAGE_REGISTRY/$STACK_NAME-erpnext:$tag")")
            done
            bases+=("$base_tag")
            clean_up "$STACK_NAME-erpnext-frappe" 0 '^base-' "$(jq -cn '$ARGS.positional' --args "${bases[@]}")"
        fi
    done

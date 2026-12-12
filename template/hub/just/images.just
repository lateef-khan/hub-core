import '../settings.just'

registry_keep := "5"

release_pattern := '^[0-9]+(\.[0-9]+)+$'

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

    hub_core_version="$(sed -n 's/^_commit: v//p' .copier-answers.yml)"
    image_apps="$(just _image-apps)"
    hub_core_images=()
    for app in $image_apps; do
        case "$app" in
            chatwoot) hub_core_images+=("ghcr.io/lateef-khan/hub-chatwoot:$hub_core_version") ;;
            erpnext)
                hub_core_images+=("ghcr.io/lateef-khan/hub-erp:$hub_core_version")
                if [ -f hub/erpnext/agno/compose.yaml ]; then
                    hub_core_images+=("ghcr.io/lateef-khan/hub-agno:$hub_core_version")
                fi
                ;;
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
        agno_image=""
        if [ "$app" = erpnext ] && [ -f hub/erpnext/agno/compose.yaml ]; then
            agno_image="$(cd erpnext && HUB_IMAGE_TAG="$version" just --evaluate HUB_AGNO_IMAGE)"
        fi

        if in_registry "$image" && { [ -z "$agno_image" ] || in_registry "$agno_image"; }; then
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
        if [ -n "$agno_image" ]; then
            built+=("$agno_image")
        fi

        if [ -n "$base_is_new" ]; then
            docker push "$base"
        fi
        docker push "$image"
        if [ -n "$agno_image" ]; then
            docker push "$agno_image"
        fi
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

            if [ -f hub/erpnext/agno/compose.yaml ]; then
                clean_up "$STACK_NAME-erpnext-agno" "{{registry_keep}}" "$release_pattern" "$(jq -cn --arg tag "$version" '[$tag]')"
            fi
        fi
    done

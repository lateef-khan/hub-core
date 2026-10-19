# The root justfile's shared recipes: the whole stack at once, and the Hub Core version. The root
# justfile imports this file and names each app with `mod <app>`.

import '../settings.just'

# List the recipes.
default:
    @just --list

# Production: start every app, in the order of stack_apps. An app that fails does not stop the others.
stack-up: (_stack "prod-up")

# Production: stop every app, in the reverse order, so the database stops last. Keeps the volumes.
stack-down: (_stack "prod-down" "reverse")

# Production: show the containers of every app.
stack-status: (_stack "prod-status")

# Writes the new HubCoreVersion into Directory.Build.props, the one pin the image builds read, and
# runs `copier update` to the tag v<version>, which rewrites hub/ and leaves the company's files
# alone. Needs copier, a clean working tree, and read access to the Hub Core repo. Review the
# change, then commit it.
# Move the whole stack to another Hub Core release: `just hub-core-bump 0.11.0`.
hub-core-bump version:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{justfile_directory()}}"
    version="{{version}}"
    version="${version#v}"
    command -v copier >/dev/null || { echo "copier is missing. Install it: pipx install copier" >&2; exit 1; }
    grep -q '<HubCoreVersion>[^<]*</HubCoreVersion>' Directory.Build.props \
        || { echo "Directory.Build.props has no <HubCoreVersion>." >&2; exit 1; }
    copier update --defaults --vcs-ref "v$version"
    sed -i "s|<HubCoreVersion>[^<]*</HubCoreVersion>|<HubCoreVersion>$version</HubCoreVersion>|" Directory.Build.props
    hub/ci/check-version.sh
    echo "Hub Core is $version everywhere. Review the change (git diff), then commit it."

# Check that hub/ is exactly Hub Core's at the pinned release, and that every part uses that release.
hub-check:
    cd "{{justfile_directory()}}" && hub/ci/check-version.sh && hub/ci/check-drift.sh

_stack recipe order="forward":
    #!/usr/bin/env bash
    set -uo pipefail
    cd "{{justfile_directory()}}"
    apps=({{stack_apps}})
    if [ "{{order}}" = "reverse" ]; then
        apps=($(printf '%s\n' "${apps[@]}" | tac))
    fi
    failed=()
    for app in "${apps[@]}"; do
        echo "== $app: {{recipe}}"
        just "$app" {{recipe}} || failed+=("$app")
    done
    if [ "${#failed[@]}" -gt 0 ]; then
        echo "{{recipe}} failed for: ${failed[*]}" >&2
        exit 1
    fi
    echo "{{recipe}} done for every app."

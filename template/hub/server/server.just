# Set up and update the stack on the company server from a laptop, over ssh. The root justfile names
# this file as a module (`mod server 'hub/server/server.just'`), so `just server <recipe>`. Nothing
# here runs on the server itself.
#
# Only committed code ships, with `git archive`. The server pulls its images: the company's from its
# image registry (image_registry in hub/settings.just) and Hub Core's from ghcr.io. A deploy never
# touches the files that live only on the server: each app's .secrets.env, secrets/prod.env (only
# the secrets recipe writes it), and the Docker volumes. The server and its folder are server_host
# and server_dir in hub/settings.just.

import '../settings.just'

# List the recipes.
default:
    @just --list

# Ubuntu's apt has a just too old for `mod`, so this installs the release that matches this
# laptop's just into /usr/local/bin. ssh -t lets sudo ask for the password. Skips the install when
# the server already has that version.
# One time: install just on the server, make the folder, and ship the code.
setup ref="HEAD":
    #!/usr/bin/env bash
    set -euo pipefail
    version="$(just --version | cut -d' ' -f2)"
    if [ "$(ssh {{server_host}} 'just --version 2>/dev/null' | cut -d' ' -f2)" = "$version" ]; then
        echo "just $version is already on {{server_host}}."
    else
        ssh -t {{server_host}} "curl --proto '=https' --tlsv1.2 -sSf https://just.systems/install.sh | sudo bash -s -- --tag $version --to /usr/local/bin"
    fi
    just sync {{ref}}
    echo "Next: the secrets recipe, then each app's prod-up (the run recipe), in the order of stack_apps."

# The ref can be a branch, tag, or commit. Refuses when HEAD is shipped and its paths have
# uncommitted changes. Writes DEPLOYED on the server with the commit. When the commit is a release
# tag (v2026.11.1), it also writes RELEASE (2026.11.1): the release whose images the server pulls.
# For any other ref it deletes RELEASE, and an app's prod-up and prod-update refuse to run.
# Ship the committed code to the server.
sync ref="HEAD":
    #!/usr/bin/env bash
    set -euo pipefail
    cd "$(git rev-parse --show-toplevel)"
    paths=({{server_paths}})
    commit="$(git rev-parse --verify "{{ref}}^{commit}")"
    if [ "$commit" = "$(git rev-parse HEAD)" ] && [ -n "$(git status --porcelain --untracked-files=no -- "${paths[@]}")" ]; then
        echo "Uncommitted changes in the shipped paths. Only committed code ships. Commit first:" >&2
        git status --short --untracked-files=no -- "${paths[@]}" >&2
        exit 1
    fi
    ssh {{server_host}} 'mkdir -p {{server_dir}}'
    git archive "$commit" -- "${paths[@]}" | ssh {{server_host}} 'tar --extract --directory={{server_dir}}'
    {
        git log -1 --format='%H%n%s%n%cI' "$commit"
        echo "shipped $(date -u +%FT%TZ)"
    } | ssh {{server_host}} 'cat > {{server_dir}}/DEPLOYED'
    tag="$(git tag --points-at "$commit" | grep -E '^v[0-9]+(\.[0-9]+)+$' | sort -V | tail -1 || true)"
    if [ -n "$tag" ]; then
        echo "${tag#v}" | ssh {{server_host}} 'cat > {{server_dir}}/RELEASE'
        echo "Shipped $(git log -1 --format='%h %s' "$commit") as release ${tag#v} to {{server_host}}:~/{{server_dir}}."
    else
        ssh {{server_host}} 'rm -f {{server_dir}}/RELEASE'
        echo "Shipped $(git log -1 --format='%h %s' "$commit") to {{server_host}}:~/{{server_dir}}. It is not a release tag, so the server has no image for it."
    fi

# A setup recipe run on the server (such as `chatwoot setup prod` or `erpnext setup prod`) writes its
# tokens and keys into the server's copy, so pull it back before the next `secrets`, or that run
# overwrites them. Keeps the laptop's old copy as secrets/prod.env.bak. Prints no values.
# Copy the server's secrets/prod.env back to this laptop.
secrets-pull:
    #!/usr/bin/env bash
    set -euo pipefail
    file="$(git rev-parse --show-toplevel)/secrets/prod.env"
    umask 077
    ssh {{server_host}} 'cat {{server_dir}}/secrets/prod.env' > "$file.pulled"
    if [ ! -s "$file.pulled" ]; then
        rm -f "$file.pulled"
        echo "The server has no secrets/prod.env." >&2
        exit 1
    fi
    [ -f "$file" ] && cp -p "$file" "$file.bak"
    mv "$file.pulled" "$file"
    chmod 600 "$file"
    echo "Copied secrets/prod.env from {{server_host}}. The old copy is secrets/prod.env.bak."

# Overwrites secrets/prod.env on the server with the laptop's copy (mode 600). Prints no values.
secrets:
    #!/usr/bin/env bash
    set -euo pipefail
    file="$(git rev-parse --show-toplevel)/secrets/prod.env"
    if [ ! -f "$file" ]; then
        echo "secrets/prod.env is missing. Run: just secrets init prod" >&2
        exit 1
    fi
    ssh {{server_host}} 'mkdir -p {{server_dir}}/secrets && umask 077 && cat > {{server_dir}}/secrets/prod.env && chmod 600 {{server_dir}}/secrets/prod.env' < "$file"
    echo "Copied secrets/prod.env to {{server_host}}."

# Ship the code, then run the app's prod-update on the server. The first start is `run <app> prod-up`.
deploy app ref="HEAD": (_app app) (sync ref)
    ssh -t {{server_host}} 'cd {{server_dir}} && just {{app}} prod-update'

# Each argument reaches the server's just as you typed it, so a quoted one stays one argument.
# Run any recipe of an app on the server, such as `run erpnext prod-up`.
[positional-arguments]
run app +recipe:
    #!/usr/bin/env bash
    set -euo pipefail
    ssh -t {{server_host}} "cd {{server_dir}} && just$(printf ' %q' "$@")"

# Show the shipped commit and the containers of every app.
status:
    ssh {{server_host}} 'cd {{server_dir}} && cat DEPLOYED && just stack-status'

# Follow the logs of one app. Ctrl-C stops.
logs app: (_app app)
    ssh -t {{server_host}} 'cd {{server_dir}} && just {{app}} prod-logs'

# Start every app on the server, in order.
stack-up:
    ssh -t {{server_host}} 'cd {{server_dir}} && just stack-up'

# Stop every app on the server, the database last. Keeps the volumes.
stack-down:
    ssh -t {{server_host}} 'cd {{server_dir}} && just stack-down'

_app app:
    #!/usr/bin/env bash
    set -euo pipefail
    for known in {{stack_apps}}; do
        [ "$known" = "{{app}}" ] && exit 0
    done
    echo "Use one of: {{stack_apps}}" >&2
    exit 1

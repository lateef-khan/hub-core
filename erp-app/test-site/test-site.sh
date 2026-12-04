#!/usr/bin/env bash
# Throwaway test sites of the ERP, started from one ready-made starter snapshot.
#
#   test-site.sh snapshot [--force]       build the starter snapshot once per version of the ERP and the framework
#   test-site.sh start <name> [app...]    a new, separate site from the snapshot (a few minutes)
#   test-site.sh bench <name> <args...>   run `bench --site erp <args>` in that site
#   test-site.sh stop <name>              delete exactly that site's containers, volumes, network, image
#   test-site.sh tunnel <name>            reopen the tunnel to a site on TEST_SITE_DOCKER_HOST
#
# See README.md. Needs docker (with compose), jq, tar and gzip (and ssh, with TEST_SITE_DOCKER_HOST).
set -Eeuo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"

LABEL=com.hubcore.test-site
SITE=erp
DB_ROOT_PASSWORD=hubcore-test
ADMIN_PASSWORD="admin"
BENCH_DIR=/home/frappe/frappe-bench
cache="${TEST_SITE_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/hub-core-test-site}"

die() { echo "$*" >&2; exit 1; }
say() { echo "== $*"; }

# TEST_SITE_DOCKER_HOST=ssh://<host> gives this script's docker calls to Docker on <host>. Only this
# script's own processes see DOCKER_HOST: the caller's shell and docker context stay as they are.
# Empty or unset: nothing changes. When it is unset (not when it is set to empty), the first line of
# ~/.config/hub-core-test-site/docker-host is used, if that file exists: a machine's own setting.
if [ -z "${TEST_SITE_DOCKER_HOST+x}" ] && [ -f "${XDG_CONFIG_HOME:-$HOME/.config}/hub-core-test-site/docker-host" ]; then
    read -r TEST_SITE_DOCKER_HOST <"${XDG_CONFIG_HOME:-$HOME/.config}/hub-core-test-site/docker-host" || true
fi
REMOTE=
if [ -n "${TEST_SITE_DOCKER_HOST:-}" ]; then
    [[ "$TEST_SITE_DOCKER_HOST" == ssh://?* ]] || die "TEST_SITE_DOCKER_HOST must look like ssh://[user@]host[:port]."
    REMOTE=1
    unset DOCKER_CONTEXT
    export DOCKER_HOST="$TEST_SITE_DOCKER_HOST"
fi

# One match of a glob (the ops kit's folders are named by copier expressions).
one() {
    local matches=("$@")
    [ -e "${matches[0]}" ] || die "Cannot find ${1}. Run this from a Hub Core checkout."
    printf '%s\n' "${matches[0]}"
}

# The pins are the ops kit's: the same framework, ERP, CRM, frappe_docker, S3 app and MariaDB a
# company's own ERP image is built from. TEST_SITE_APPS_JSON and TEST_SITE_FRAPPE_BRANCH replace
# the first two, for a company whose pins differ.
load_pins() {
    local kit_compose kit_build kit_dockerfile
    kit_compose="$(one "$repo"/template/hub/*erpnext*/compose.yaml)"
    kit_build="$(one "$repo"/template/hub/*erpnext*/build.sh)"
    kit_dockerfile="$(one "$repo"/template/*erpnext*/image/Dockerfile)"
    APPS_JSON="${TEST_SITE_APPS_JSON:-$(one "$repo"/template/*erpnext*/apps.json)}"
    [ -f "$APPS_JSON" ] || die "$APPS_JSON is not a file."
    FRAPPE_BRANCH="${TEST_SITE_FRAPPE_BRANCH:-$(grep -oP '^FRAPPE_BRANCH="\K[^"]+' "$kit_build" || true)}"
    FRAPPE_DOCKER_CONTEXT="$(grep -oP '^FRAPPE_DOCKER_CONTEXT="\Khttps://[^"]+' "$kit_build" || true)"
    DB_IMAGE="$(grep -oP '^\s+image:\s*\Kmariadb:\S+' "$kit_compose" || true)"
    ERPNEXT_S3_COMMIT="$(grep -oP '^ARG ERPNEXT_S3_COMMIT=\K\w+' "$kit_dockerfile" || true)"
    for pin in FRAPPE_BRANCH FRAPPE_DOCKER_CONTEXT DB_IMAGE ERPNEXT_S3_COMMIT; do
        [ -n "${!pin}" ] || die "Cannot read $pin from the ops kit ($kit_build, $kit_compose, $kit_dockerfile)."
    done
    # The name says which versions: a new framework, ERP or CRM makes a new name, so the old
    # snapshot is never used for it. The hash covers the rest of what the image is built from.
    local apps hash
    apps="$(jq -r '[.[] | "\(.url | split("/") | last)-\(.branch)"] | join("_")' "$APPS_JSON")"
    hash="$({ printf '%s\n' "$FRAPPE_BRANCH" "$FRAPPE_DOCKER_CONTEXT" "$DB_IMAGE" "$ERPNEXT_S3_COMMIT"; cat "$APPS_JSON" "$here/starter.Dockerfile" "$here/compose.build.yaml" "$here/neutral_setup.py"; } | sha256sum | cut -c1-8)"
    TAG="frappe-${FRAPPE_BRANCH}_${apps}_${hash}"
    STARTER="hubcore-erp-starter:$TAG"
    SNAPSHOT_DIR="$cache/$TAG"
    export TAG APPS_JSON FRAPPE_BRANCH FRAPPE_DOCKER_CONTEXT ERPNEXT_S3_COMMIT DB_IMAGE DB_ROOT_PASSWORD
}

# <name> is part of Docker names, so it is short and plain. No hyphen: <name>-... then never begins
# another site's name.
check_name() {
    [[ "${1:-}" =~ ^[a-z][a-z0-9]{1,19}$ ]] || die "The name is 2 to 20 characters: a letter, then lower-case letters and digits."
}

# Everything with the site's label. Docker lists only what test-site.sh made for that name.
labelled() { # <kind: ps|network|volume|image> <name>
    case "$1" in
        ps) docker ps --all --quiet --filter "label=$LABEL=$2" ;;
        network) docker network ls --quiet --filter "label=$LABEL=$2" ;;
        volume) docker volume ls --quiet --filter "label=$LABEL=$2" ;;
        image) docker image ls --quiet --filter "label=$LABEL=$2" ;;
    esac
}

# Deletes exactly what carries the label: containers, then the network, volumes and image.
remove_site() { # <name>
    local name="$1" ids
    ids="$(labelled ps "$name")"
    # shellcheck disable=SC2086 # one id per line
    [ -z "$ids" ] || docker rm --force --volumes $ids >/dev/null
    ids="$(labelled network "$name")"
    # shellcheck disable=SC2086
    [ -z "$ids" ] || docker network rm $ids >/dev/null
    ids="$(labelled volume "$name")"
    # shellcheck disable=SC2086
    [ -z "$ids" ] || docker volume rm $ids >/dev/null
    ids="$(labelled image "$name")"
    # shellcheck disable=SC2086
    [ -z "$ids" ] || docker image rm $ids >/dev/null
}

# docker compose for one site (project <name>), with the settings compose.yaml reads.
site_compose() { # <name> <image> <compose args...>
    local name="$1" image="$2"
    shift 2
    SITE_NAME="$name" SITE_IMAGE="$image" DB_IMAGE="$DB_IMAGE" DB_ROOT_PASSWORD="$DB_ROOT_PASSWORD" \
        docker compose --project-name "$name" --file "$here/compose.yaml" "$@"
}

in_backend() { # <name> <image> <command...>: as the bench user, in the bench folder
    local name="$1" image="$2"
    shift 2
    site_compose "$name" "$image" exec -T backend "$@"
}

wait_for_site() { # <name> <image>
    for _ in $(seq 1 180); do
        if site_compose "$1" "$2" exec -T frontend curl --fail --silent --output /dev/null http://127.0.0.1:8080/api/method/ping 2>/dev/null; then
            return 0
        fi
        sleep 1
    done
    die "The ERP never answered. Look at: docker logs $1-backend-1"
}

# A site on another machine has its web port on 127.0.0.1 of that machine. The tunnel makes the same
# port answer here. ssh keeps it as a control master with its own socket, so `stop` closes exactly
# that tunnel, and nothing else, with `ssh -O exit`. The socket's name holds the site and the host.
tunnel_ssh() { # <ssh args...>: ssh to the Docker host (the ssh:// URL, minus any path)
    local dest="${DOCKER_HOST#ssh://}"
    ssh -o BatchMode=yes -S "$TUNNEL_SOCKET" "$@" "ssh://${dest%%/*}"
}

tunnel_init() { # <name>: sets TUNNEL_SOCKET
    local dir="${XDG_RUNTIME_DIR:-/tmp}/hubcore-test-site-tunnels-$(id -u)"
    mkdir -p -m 700 "$dir"
    TUNNEL_SOCKET="$dir/$1.$(printf '%s' "$DOCKER_HOST" | cksum | cut -d' ' -f1).sock"
}

site_port() { # <name>: the web port Docker chose, on the Docker host
    docker port "$1-frontend-1" 8080 | head -n 1 | sed 's/.*://'
}

tunnel_open() { # <name> <port>
    [ -n "$REMOTE" ] || return 0
    tunnel_init "$1"
    if tunnel_ssh -O check 2>/dev/null; then
        return 0
    fi
    rm -f "$TUNNEL_SOCKET" # a dead one: ssh would run without the control master if the file was there
    tunnel_ssh -f -N -M -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L "127.0.0.1:$2:127.0.0.1:$2" \
        || die "Cannot open the tunnel from 127.0.0.1:$2 to the Docker host. Is the port free here? Retry: $0 tunnel $1"
}

tunnel_close() { # <name>
    [ -n "$REMOTE" ] || return 0
    tunnel_init "$1"
    tunnel_ssh -O exit 2>/dev/null || true
    rm -f "$TUNNEL_SOCKET"
}

cmd_snapshot() {
    local force=0
    case "${1:-}" in
        "") ;;
        --force) force=1 ;;
        *) die "usage: test-site.sh snapshot [--force]" ;;
    esac
    load_pins
    mkdir -p "$cache"
    exec 9>"$cache/.lock"
    flock -n 9 || die "Another snapshot is running."

    if [ -f "$SNAPSHOT_DIR/READY" ] && docker image inspect "$STARTER" >/dev/null 2>&1 && [ "$force" -eq 0 ]; then
        echo "The snapshot $TAG is ready. Use --force to build it again."
        return 0
    fi

    local build=hubcore-snapshot-build started
    started=$SECONDS
    remove_site "$build"
    rm -rf "$SNAPSHOT_DIR" "$SNAPSHOT_DIR.partial"
    mkdir -p "$SNAPSHOT_DIR.partial"
    trap 'remove_site '"$build" EXIT

    # The name holds every input, so an image of this name is the right one: it is built again only
    # when it is missing, or with --force. That lets a snapshot that failed after the build resume.
    if [ "$force" -eq 1 ] || ! docker image inspect "$STARTER" >/dev/null 2>&1; then
        say "Build the starter image $STARTER (the framework and the apps from source: 15-30 minutes)"
        # Docker's cache does not see a change in apps.json (a build secret), so build from nothing.
        docker compose --file "$here/compose.build.yaml" build --no-cache base
        docker compose --file "$here/compose.build.yaml" build starter
    fi

    say "Make the site, run the setup wizard"
    site_compose "$build" "$STARTER" up --detach --wait db redis-cache redis-queue
    site_compose "$build" "$STARTER" run --rm --no-deps configurator
    site_compose "$build" "$STARTER" up --detach --no-deps backend
    in_backend "$build" "$STARTER" bench new-site "$SITE" --mariadb-user-host-login-scope=% \
        --db-root-username=root --db-root-password="$DB_ROOT_PASSWORD" \
        --admin-password="$ADMIN_PASSWORD" --install-app erpnext
    in_backend "$build" "$STARTER" bash -c "cd sites && ../env/bin/python -" <"$here/neutral_setup.py"

    say "Save the database and the sites folder"
    # A stopped database has flushed everything to its files, so the copy restores as it was.
    site_compose "$build" "$STARTER" stop
    docker run --rm --user root --entrypoint tar --volume "${build}_db:/data:ro" "$DB_IMAGE" \
        --create --gzip --file - --directory /data . >"$SNAPSHOT_DIR.partial/db.tar.gz"
    docker run --rm --user root --entrypoint tar --volume "${build}_sites:/data:ro" "$STARTER" \
        --create --gzip --exclude=./assets --file - --directory /data . >"$SNAPSHOT_DIR.partial/sites.tar.gz"
    printf 'tag=%s\nbuilt=%s\nseconds=%s\n' "$TAG" "$(date -u +%FT%TZ)" "$((SECONDS - started))" >"$SNAPSHOT_DIR.partial/READY"
    mv "$SNAPSHOT_DIR.partial" "$SNAPSHOT_DIR"

    remove_site "$build"
    trap - EXIT
    echo "Snapshot $TAG built in $(((SECONDS - started) / 60)) min $(((SECONDS - started) % 60)) s. Files: $SNAPSHOT_DIR"
}

# Each arg is a folder with a framework app (<folder>/<app>/hooks.py). Sets APP_NAMES (to install, in
# order) and fills the build context $1 with the folders.
prepare_apps() { # <context dir> <args...>
    local ctx="$1" arg dir name
    shift
    APP_NAMES=()
    FOLDER_APPS=()
    for arg in "$@"; do
        [ -d "$arg" ] || die "$arg is not a folder."
        dir="$(cd "$arg" && pwd)"
        name="$(basename "$dir")"
        [ -f "$dir/$name/hooks.py" ] || die "$dir is not a framework app folder: there is no $dir/$name/hooks.py."
        FOLDER_APPS+=("$dir")
        case " ${APP_NAMES[*]:-} frappe erpnext " in *" $name "*) die "The app $name is given twice, or is already on the site." ;; esac
        APP_NAMES+=("$name")
    done
    mkdir -p "$ctx/apps"
    for dir in "${FOLDER_APPS[@]:-}"; do
        [ -n "$dir" ] || continue
        tar --create --directory "$(dirname "$dir")" --exclude=.git --exclude=node_modules --exclude=__pycache__ \
            --exclude=.pytest_cache --exclude=.ruff_cache "$(basename "$dir")" | tar --extract --directory "$ctx/apps"
    done
}

cmd_start() {
    local name="${1:-}" started=$SECONDS
    check_name "$name"
    shift
    load_pins
    if [ ! -f "$SNAPSHOT_DIR/READY" ] || ! docker image inspect "$STARTER" >/dev/null 2>&1; then
        die "No snapshot for these versions ($TAG). Run: $0 snapshot"
    fi

    # Never touch what is not ours: stop if anything already carries the name.
    local image="hubcore-site-$name:local" clash
    clash="$({ docker ps --all --format '{{.Names}}'; docker volume ls --format '{{.Name}}'; \
        docker network ls --format '{{.Name}}'; docker image ls --format '{{.Repository}}:{{.Tag}}'; } \
        | grep -E "^${name}[-_]|^hubcore-site-${name}:" || true)"
    [ -z "$clash" ] || die "Docker already has things named $name (listed below). Pick another name, or run: $0 stop $name
$clash"

    local ctx
    ctx="$(mktemp -d)"
    trap 'rm -rf '"$ctx" EXIT
    prepare_apps "$ctx" "$@"
    cp -r "$(one "$repo"/template/hub/*erpnext*/nginx)" "$ctx/nginx"

    say "Build the site's image: the snapshot's code plus ${APP_NAMES[*]:-no apps}"
    docker build --quiet --label "$LABEL=$name" --build-arg "STARTER=$STARTER" \
        --build-arg "APPS=${APP_NAMES[*]:-}" --file "$here/site.Dockerfile" --tag "$image" "$ctx" >/dev/null

    # From here on a failure leaves the site as it is, for you to look at.
    trap 'echo "The start failed. The site is left as it is. Delete it with: $0 stop '"$name"'" >&2' ERR

    say "Copy the snapshot into the site's own volumes"
    site_compose "$name" "$image" create >/dev/null
    docker run --rm --interactive --user root --entrypoint tar --volume "${name}_db:/data" "$DB_IMAGE" \
        --extract --gzip --numeric-owner --file - --directory /data <"$SNAPSHOT_DIR/db.tar.gz"
    docker run --rm --interactive --user root --entrypoint tar --volume "${name}_sites:/data" "$image" \
        --extract --gzip --numeric-owner --file - --directory /data <"$SNAPSHOT_DIR/sites.tar.gz"

    say "Start the site"
    site_compose "$name" "$image" up --detach
    wait_for_site "$name" "$image"
    local app
    for app in "${APP_NAMES[@]:-}"; do
        [ -n "$app" ] || continue
        in_backend "$name" "$image" bench --site "$SITE" install-app "$app"
    done

    say "Migrate"
    in_backend "$name" "$image" bench --site "$SITE" migrate
    in_backend "$name" "$image" bench --site "$SITE" clear-cache
    trap - ERR

    local port
    port="$(site_compose "$name" "$image" port frontend 8080 | sed 's/.*://')"
    tunnel_open "$name" "$port"
    cat <<MSG

Site $name is ready in $((SECONDS - started)) s.
  URL:        http://127.0.0.1:$port/login   (user Administrator, password $ADMIN_PASSWORD)
  Apps:       erpnext${APP_NAMES[*]:+ ${APP_NAMES[*]}}
  Run bench:  $0 bench $name <bench command>      e.g. $0 bench $name list-apps
              (same as: ${REMOTE:+DOCKER_HOST=$DOCKER_HOST }docker exec -w $BENCH_DIR $name-backend-1 bench --site $SITE <bench command>)
  Delete it:  $0 stop $name
MSG
    [ -z "$REMOTE" ] || echo "  Tunnel:     127.0.0.1:$port here -> the Docker host; reopen it with $0 tunnel $name; stop closes it"
}

cmd_tunnel() {
    local name="${1:-}"
    check_name "$name"
    [ -n "$REMOTE" ] || die "tunnel is for a site on another machine. Set TEST_SITE_DOCKER_HOST=ssh://<host>."
    [ -n "$(labelled ps "$name")" ] || die "No test site named $name."
    local port
    port="$(site_port "$name")"
    [ -n "$port" ] || die "The site $name has no web port. Is it running?"
    tunnel_open "$name" "$port"
    echo "Tunnel open: http://127.0.0.1:$port/login"
}

cmd_bench() {
    local name="${1:-}"
    check_name "$name"
    shift
    [ -n "$(labelled ps "$name")" ] || die "No test site named $name."
    local tty=(--interactive)
    [ -t 0 ] && [ -t 1 ] && tty+=(--tty)
    exec docker exec "${tty[@]}" --workdir "$BENCH_DIR" "$name-backend-1" bench --site "$SITE" "$@"
}

cmd_stop() {
    local name="${1:-}"
    check_name "$name"
    tunnel_close "$name"
    if [ -z "$(labelled ps "$name")$(labelled network "$name")$(labelled volume "$name")$(labelled image "$name")" ]; then
        echo "No test site named $name. Nothing to delete."
        return 0
    fi
    remove_site "$name"
    echo "Deleted the containers, network, volumes and image of $name."
}

case "${1:-}" in
    snapshot) shift; cmd_snapshot "$@" ;;
    start) shift; cmd_start "$@" ;;
    bench) shift; cmd_bench "$@" ;;
    stop) shift; cmd_stop "$@" ;;
    tunnel) shift; cmd_tunnel "$@" ;;
    *) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac

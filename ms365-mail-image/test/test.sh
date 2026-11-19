#!/usr/bin/env bash
# Runs the built image with no network, as Open WebUI would use it, and checks what the mail drafter
# relies on: it refuses to start without the company's own app id (and the other three settings), the
# bridge refuses a call with no key or a wrong one, a session lists exactly the three tools and no other,
# the Microsoft permissions those tools need are Mail.ReadWrite and no Mail.Send, and a company's own
# tool list (HUB_MS365_MAIL_TOOLS) replaces the three, exactly, and is refused when it holds anything
# but tool names. The Microsoft
# credentials are made-up ids: nothing reaches Microsoft, and the checks need no tenant. Needs docker.
#
#   ms365-mail-image/test/test.sh <image>
set -euo pipefail

image="${1:?usage: test.sh <image>}"
here="$(cd "$(dirname "$0")" && pwd)"
name="hub-ms365-mail-test-$$"
key=test-key
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
pass() { echo "OK: $*"; }
step() { echo "== $*"; }

# The four settings the container needs, with made-up values; `without <NAME>` leaves one out.
settings=(MS365_MCP_TENANT_ID=00000000-0000-0000-0000-000000000001 MS365_MCP_CLIENT_ID=00000000-0000-0000-0000-000000000002
    MS365_MCP_CLIENT_SECRET=made-up-secret SUPERGATEWAY_API_KEY="$key")
env_args() {
    local setting
    for setting in "${settings[@]}"; do
        if [ "${setting%%=*}" != "${1:-}" ]; then
            printf -- '-e\n%s\n' "$setting"
        fi
    done
}

step "It refuses to start when a setting is empty, and names it"
for var in MS365_MCP_TENANT_ID MS365_MCP_CLIENT_ID MS365_MCP_CLIENT_SECRET SUPERGATEWAY_API_KEY; do
    mapfile -t args < <(env_args "$var")
    if output="$(docker run --rm --network none "${args[@]}" "$image" 2>&1)"; then
        fail "the container started without $var"
    fi
    grep -q "$var" <<<"$output" || fail "the refusal does not name $var: $output"
done
pass "no tenant id, client id, client secret or bridge key, no start"

step "The permissions of the three tools"
mapfile -t args < <(env_args)
permissions="$(docker run --rm --network none --entrypoint ms-365-mcp-server "${args[@]}" "$image" \
    --app-mode --enabled-tools-file /etc/hub-ms365-mail/tools.txt --list-permissions | jq -c .effectivePermissions)"
[ "$permissions" = '["Mail.ReadBasic.All","Mail.ReadWrite"]' ] || fail "the effective permissions: $permissions"
pass "Mail.ReadWrite and Mail.ReadBasic.All, no Mail.Send"

# start <tool list>: starts the container as compose does, with HUB_MS365_MAIL_TOOLS set to the list
# (empty when the company sets none), and waits until it answers.
start() {
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker run -d --network none --name "$name" "${args[@]}" -e HUB_MS365_MAIL_TOOLS="$1" "$image" >/dev/null
    for _ in $(seq 60); do
        if docker exec "$name" wget -q -O /dev/null http://127.0.0.1:8000/healthz 2>/dev/null; then break; fi
        sleep 1
    done
}

step "The bridge and the tools, with no tool list of the company's"
start ""
answers="$(docker exec -i "$name" node - "$key" < "$here/mcp-client.mjs")"
expected="$(printf 'health=200\nno_key=401\nwrong_key=401\ntools=create-shared-mailbox-reply-draft,get-shared-mailbox-message,list-shared-mailbox-folder-messages')"
[ "$answers" = "$expected" ] || fail "the bridge answered: $answers"
pass "health 200, a call with no key or a wrong key refused (401), and exactly the three tools"

step "A company's own tool list replaces the three"
start "list-shared-mailbox-folder-messages, move-shared-mailbox-message,update-shared-mailbox-message"
tools="$(docker exec -i "$name" node - "$key" < "$here/mcp-client.mjs" | grep '^tools=')"
[ "$tools" = "tools=list-shared-mailbox-folder-messages,move-shared-mailbox-message,update-shared-mailbox-message" ] \
    || fail "the server lists, with the company's list: $tools"
pass "exactly the company's three tools"

step "It refuses a tool list that holds anything but tool names, and names it"
for entry in '.*' "get-shared-mailbox-message'"; do
    if output="$(docker run --rm --network none "${args[@]}" -e HUB_MS365_MAIL_TOOLS="list-shared-mailbox-folder-messages,$entry" "$image" 2>&1)"; then
        fail "the container started with the tool list entry $entry"
    fi
    grep -qF -- "$entry" <<<"$output" || fail "the refusal does not name $entry: $output"
done
pass "a pattern or a quote in the list, no start"

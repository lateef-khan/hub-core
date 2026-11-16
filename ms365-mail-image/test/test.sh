#!/usr/bin/env bash
# Runs the built image with no network, as Open WebUI would use it, and checks what the mail drafter
# relies on: it refuses to start without the company's own app id (and the other three settings), the
# bridge refuses a call with no key or a wrong one, a session lists exactly the three tools and no other,
# and the Microsoft permissions those tools need are Mail.ReadWrite and no Mail.Send. The Microsoft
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

step "Start"
docker run -d --network none --name "$name" "${args[@]}" "$image" >/dev/null
for _ in $(seq 60); do
    if docker exec "$name" wget -q -O /dev/null http://127.0.0.1:8000/healthz 2>/dev/null; then break; fi
    sleep 1
done

step "The bridge and the tools"
answers="$(docker exec -i "$name" node - "$key" < "$here/mcp-client.mjs")"
expected="$(printf 'health=200\nno_key=401\nwrong_key=401\ntools=create-shared-mailbox-reply-draft,get-shared-mailbox-message,list-shared-mailbox-folder-messages')"
[ "$answers" = "$expected" ] || fail "the bridge answered: $answers"
pass "health 200, a call with no key or a wrong key refused (401), and exactly the three tools"

#!/usr/bin/env bash
# Proves the open-webui app is up. Every check runs curl inside the Open WebUI container, because
# in production no service has a port on the host. The hub program says what each of its features is
# doing (/health): a running one is checked below, one that is off (a setting is missing) is named
# and skipped, and one that cannot start is a failure. The Hub terminal and the mail server are checked the same way.
#
#   CHECK_API_KEY=<open webui administrator api key> hub/open-webui/check.sh <docker compose command>
#
# The key is only for the model list; without it that check is skipped. It comes in the environment
# and goes to curl on standard input, so it is never on a command line, where anyone on the host
# could read it.
set -euo pipefail

compose="${1:?usage: CHECK_API_KEY=<key> check.sh <docker compose command>}"
api_key="${CHECK_API_KEY:-}"
failed=0

pass() { echo "OK: $1"; }
miss() { echo "FAIL: $1" >&2; failed=1; }
skip() { echo "SKIP: $1"; }

running="$(bash -c "$compose ps --services --status running")"
is_running() { grep -qx "$1" <<<"$running"; }

# The HTTP status of one call, made from inside the Open WebUI container. 000 means no answer.
status_of() { # status_of <method> <url> [data]
    local data="${3:-}"
    if [ -z "$data" ]; then data='{}'; fi
    bash -c "$compose exec -T open-webui curl --silent --output /dev/null --write-out '%{http_code}' --request $1 --header 'Content-Type: application/json' --data '$data' --max-time 10 $2" || true
}

if is_running open-webui; then
    status="$(status_of GET http://127.0.0.1:8080/health)"
    if [ "$status" = 200 ]; then pass "Open WebUI answers /health"; else miss "Open WebUI /health answered $status"; fi
else
    miss "Open WebUI is not running"
fi

if [ -n "$api_key" ] && is_running open-webui; then
    models="$(printf 'Authorization: Bearer %s\n' "$api_key" \
        | bash -c "$compose exec -T open-webui curl --silent --max-time 20 --header @- http://127.0.0.1:8080/api/models")"
    count="$(jq '.data | length' <<<"$models" 2>/dev/null || echo 0)"
    if [ "$count" -gt 0 ]; then pass "Open WebUI lists $count models"; else miss "Open WebUI lists no models (run: just open-webui setup)"; fi
else
    skip "the model list (no administrator API key given)"
fi

# What the hub program says about its features.
health=""
if is_running hub-agents && is_running open-webui; then
    health="$(bash -c "$compose exec -T open-webui curl --silent --max-time 10 http://hub-agents:8801/health" || true)"
fi
if [ -n "$health" ] && jq -e .features >/dev/null 2>&1 <<<"$health"; then
    pass "hub-agents answers /health"
else
    miss "hub-agents does not answer /health"
    health='{"features":{}}'
fi
state_of() { jq -r --arg feature "$1" '.features[$feature].state // "missing"' <<<"$health"; }
reason_of() { jq -r --arg feature "$1" '.features[$feature].reason // ""' <<<"$health"; }

# The state each feature reports. Only a running feature is probed below.
for feature in webchat phone kb calls desk; do
    case "$(state_of "$feature")" in
        running) pass "$feature is running" ;;
        off) echo "OFF: $feature ($(reason_of "$feature"))" ;;
        *) miss "$feature is not running: $(state_of "$feature") $(reason_of "$feature")" ;;
    esac
done
up() { [ "$(state_of "$1")" = running ]; }

# Any HTTP answer shows the feature is listening.
listening() { # listening <feature> <method> <url> <data>
    if ! up "$1"; then return; fi
    local status
    status="$(status_of "$2" "$3" "${4:-}")"
    if [ "$status" != 000 ]; then pass "$1 answers ($status)"; else miss "$1 does not answer"; fi
}

# The status a call must get.
expects() { # expects <feature> <status> <method> <url> <what>
    if ! up "$1"; then return; fi
    local status
    status="$(status_of "$3" "$4")"
    if [ "$status" = "$2" ]; then pass "$5"; else miss "$5: answered $status, expected $2"; fi
}

private=http://hub-agents:8801
public=http://hub-agents:8800
listening kb POST "$private/kb/mcp"
listening webchat POST "$private/webchat/chatwoot"
expects phone 401 POST "$public/phone/webhook" "the phone webhook refuses an unsigned POST"
expects calls 404 POST "$public/calls/goto/webhook/not-the-secret" "the GoTo webhook refuses a wrong secret"
if up desk; then
    status="$(status_of GET "$public/desk/open")"
    case "$status" in
        3??) pass "desk sends a signed-out visit on to ERPNext ($status)" ;;
        *) miss "desk /desk/open answered $status, expected a redirect" ;;
    esac
fi
# The routes with no password are on the private port only: the tunnel reaches the public one.
if is_running hub-agents; then
    for route in webchat/tool webchat/chatwoot phone/tool; do
        status="$(status_of POST "$public/$route")"
        if [ "$status" = 404 ]; then pass "the public port does not answer /$route"; else miss "the public port answered $status to /$route, expected 404"; fi
    done
fi

# The Hub terminal, when it is on: it answers /health, and refuses a call that has no key.
if is_running open-terminal; then
    terminal=http://open-terminal:8000
    status="$(status_of GET "$terminal/health")"
    if [ "$status" = 200 ]; then pass "the Hub terminal answers /health"; else miss "the Hub terminal /health answered $status"; fi
    status="$(status_of GET "$terminal/files/cwd")"
    if [ "$status" = 401 ] || [ "$status" = 403 ]; then pass "the Hub terminal refuses a call with no key ($status)"; else miss "the Hub terminal answered $status to a call with no key, expected 401"; fi
else
    echo "OFF: the Hub terminal (OPENWEBUI_TERMINAL_ENABLED is not true, or OPENWEBUI_TERMINAL_API_KEY is not set)"
fi

# The Microsoft 365 mail server, when it is on: it answers /healthz, and refuses a call that has no key.
# Nothing here reaches Microsoft.
if is_running ms365-mail; then
    mail=http://ms365-mail:8000
    status="$(status_of GET "$mail/healthz")"
    if [ "$status" = 200 ]; then pass "the mail server answers /healthz"; else miss "the mail server /healthz answered $status"; fi
    status="$(status_of POST "$mail/mcp")"
    if [ "$status" = 401 ]; then pass "the mail server refuses a call with no key (401)"; else miss "the mail server answered $status to a call with no key, expected 401"; fi
else
    echo "OFF: the mail server (OPENWEBUI_MS365_MAIL_ENABLED is not true, or a setting is empty: just open-webui up says which)"
fi

exit "$failed"

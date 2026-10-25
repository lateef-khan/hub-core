#!/usr/bin/env bash
# Proves the open-webui app is up. Every check runs curl inside the Open WebUI container, because
# in production no service has a port on the host. A service that is not running is skipped.
#
#   hub/open-webui/check.sh <docker compose command> [open webui administrator api key]
#
# The key is only for the model list; without it that check is skipped.
set -euo pipefail

compose="${1:?usage: check.sh <docker compose command> [api key]}"
api_key="${2:-}"
failed=0

pass() { echo "OK: $1"; }
miss() { echo "FAIL: $1" >&2; failed=1; }
skip() { echo "SKIP: $1"; }

running="$(bash -c "$compose --profile agents ps --services --status running")"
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
    models="$(bash -c "$compose exec -T open-webui curl --silent --max-time 20 --header 'Authorization: Bearer $api_key' http://127.0.0.1:8080/api/models")"
    count="$(jq '.data | length' <<<"$models" 2>/dev/null || echo 0)"
    if [ "$count" -gt 0 ]; then pass "Open WebUI lists $count models"; else miss "Open WebUI lists no models (run: just open-webui setup)"; fi
else
    skip "the model list (no administrator API key given)"
fi

# Any HTTP answer shows the program is listening.
listening() { # listening <service> <method> <url> <data>
    if ! is_running "$1"; then skip "$1 is not running"; return; fi
    local status
    status="$(status_of "$2" "$3" "${4:-}")"
    if [ "$status" != 000 ]; then pass "$1 answers ($status)"; else miss "$1 does not answer"; fi
}

# The status a call must get.
expects() { # expects <service> <status> <method> <url> <what>
    if ! is_running "$1"; then skip "$1 is not running"; return; fi
    local status
    status="$(status_of "$3" "$4")"
    if [ "$status" = "$2" ]; then pass "$5"; else miss "$5: answered $status, expected $2"; fi
}

listening kb POST http://kb:8791/mcp
listening glue POST http://glue:8787/chatwoot
expects sideband 401 POST http://sideband:8792/webhook "the phone webhook refuses an unsigned POST"
expects calls 404 POST http://calls:8793/goto/webhook/not-the-secret "the GoTo webhook refuses a wrong secret"
if is_running desk; then
    status="$(status_of GET http://desk:8794/desk/open)"
    case "$status" in
        3??) pass "desk sends a signed-out visit on to ERPNext ($status)" ;;
        *) miss "desk /desk/open answered $status, expected a redirect" ;;
    esac
else
    skip "desk is not running"
fi

exit "$failed"

#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "$0")/../.." && pwd)"
erpnext="$(printf '%s\n' "$repo"/template/hub/*erpnext*)"
work="$(mktemp -d)"
net="api-ext-test-$$"
backend="$net-backend"
frontend="$net-frontend"
trap 'docker rm -f "$frontend" "$backend" >/dev/null 2>&1 || true; docker network rm "$net" >/dev/null 2>&1 || true; rm -rf "$work"' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

pin="$(sed -n 's|^FRAPPE_DOCKER_CONTEXT="https://github.com/frappe/frappe_docker.git#\([0-9a-f]*\)"$|\1|p' "$erpnext/build.sh")"
[ -n "$pin" ] || fail "no frappe_docker commit in $erpnext/build.sh"
stock="https://raw.githubusercontent.com/frappe/frappe_docker/$pin/resources/core/nginx"
mkdir -p "$work/templates" "$work/bin"
curl -fsSL -o "$work/templates/frappe.conf.template" "$stock/nginx-template.conf"
curl -fsSL -o "$work/bin/nginx-entrypoint.sh" "$stock/nginx-entrypoint.sh"
cp "$erpnext/nginx/security_headers.conf" "$work/templates/"
cp "$erpnext/nginx/hub-nginx-entrypoint.sh" "$work/bin/"
chmod -R a+rX "$work"

cat >"$work/echo.py" <<'PY'
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Echo(BaseHTTPRequestHandler):
    def answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        got = {
            "method": self.command,
            "path": self.path,
            "authorization": self.headers.get("Authorization"),
            "cookie": self.headers.get("Cookie"),
            "body": self.rfile.read(length).decode(),
        }
        if self.path.startswith("/ask/"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(f"data: {json.dumps(got)}\n\n".encode())
            self.wfile.flush()
            time.sleep(2)
            self.wfile.write(b"data: end\n\n")
            return
        out = json.dumps(got).encode()
        self.send_response(201 if self.command == "POST" else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Backend", "echo")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_POST = do_PUT = do_DELETE = answer


ThreadingHTTPServer(("0.0.0.0", 8000), Echo).serve_forever()
PY

docker network create "$net" >/dev/null
docker run --detach --name "$backend" --network "$net" --network-alias agno --volume "$work/echo.py:/echo.py:ro" \
    python:3.12-alpine python /echo.py >/dev/null
docker run --detach --name "$frontend" --network "$net" --publish 127.0.0.1::8080 \
    --volume "$work/templates/frappe.conf.template:/templates/nginx/frappe.conf.template:ro" \
    --volume "$work/templates/security_headers.conf:/templates/nginx/security_headers.conf:ro" \
    --volume "$work/bin/nginx-entrypoint.sh:/usr/local/bin/nginx-entrypoint.sh:ro" \
    --volume "$work/bin/hub-nginx-entrypoint.sh:/usr/local/bin/hub-nginx-entrypoint.sh:ro" \
    --env BACKEND="$backend:8000" --env SOCKETIO="$backend:8000" --env FRAPPE_SITE_NAME_HEADER=erp \
    --env PROXY_READ_TIMEOUT=120 --env CLIENT_MAX_BODY_SIZE=50m --env HUB_AGNO_URL=http://agno:8000 \
    --entrypoint bash nginx:1.26.3 \
    -c 'rm -f /etc/nginx/conf.d/default.conf && mkdir -p /etc/nginx/snippets && exec hub-nginx-entrypoint.sh' >/dev/null

base="http://$(docker port "$frontend" 8080/tcp | head -n 1)"
for _ in $(seq 1 60); do
    if curl -fsS -o /dev/null "$base/api/method/ping" 2>/dev/null; then
        break
    fi
    sleep 1
done
curl -fsS -o /dev/null "$base/api/method/ping" || fail "the frontend did not answer: $(docker logs "$frontend" 2>&1 | tail -5)"

reaches() {
    local ask="$1" want="$2" got
    shift 2
    got="$(curl -fsS "$@" "$base$ask")" || fail "$ask: the frontend did not pass on the backend's answer"
    [ "$(jq -r .path <<<"$got")" = "$want" ] || fail "$ask reached $(jq -r .path <<<"$got"), not $want"
    echo "$got"
}

body='{"order":"SO-0001","lines":[{"item":"P-1","qty":2}]}'
got="$(reaches '/api/ext/sole/v1/parts_orders?dry_run=1' '/api/method/sole.v1.parts_orders?dry_run=1' \
    --request POST --header 'Authorization: Bearer key:secret' --header 'Content-Type: application/json' --data "$body" \
    --dump-header "$work/headers")"
[ "$(jq -r .method <<<"$got")" = POST ] || fail "the POST reached the backend as $(jq -r .method <<<"$got")"
[ "$(jq -r .authorization <<<"$got")" = 'Bearer key:secret' ] || fail "the Bearer header did not reach the backend"
[ "$(jq -r .body <<<"$got")" = "$body" ] || fail "the body did not reach the backend as it was sent"
head -n 1 "$work/headers" | grep -q ' 201' || fail "the backend's 201 came back as $(head -n 1 "$work/headers")"
grep -qi '^X-Backend: echo' "$work/headers" || fail "the backend's own header did not come back"
echo "ok: POST /api/ext/sole/v1/parts_orders reaches /api/method/sole.v1.parts_orders with its body, Bearer and query"

reaches /api/ext/acme_2/v12/stock_levels /api/method/acme_2.v12.stock_levels >/dev/null
echo "ok: GET /api/ext/acme_2/v12/stock_levels reaches /api/method/acme_2.v12.stock_levels"

for ask in \
    /api/ext/frappe/client/get_count \
    /api/ext/Sole/v1/parts_orders \
    /api/ext/sole/V1/parts_orders \
    /api/ext/sole/v1/parts-orders \
    /api/ext/sole/v1/parts.orders \
    /api/ext/sole/v1/parts%2Eorders \
    /api/ext/sole/v/parts_orders \
    /api/ext/sole/v1/parts_orders/more \
    /api/ext/sole/v1 \
    /api/extra/sole/v1/parts_orders; do
    reaches "$ask" "$ask" >/dev/null
    echo "ok: $ask is not rewritten"
done

for ask in '/api/method/frappe.client.get_count?doctype=Item' '/api/resource/Item?limit=1' /api/v2/method/ping; do
    reaches "$ask" "$ask" >/dev/null
    echo "ok: $ask passes as it is"
done

run='{"threadId":"thread-1","runId":"run-1","messages":[],"tools":[],"context":[],"state":{},"forwardedProps":{}}'
curl -fsS -N --request POST --header 'Authorization: Bearer the-note' --header 'Cookie: sid=the-session' \
    --header 'Content-Type: application/json' --data "$run" --write-out '%{time_starttransfer} %{time_total}\n' \
    --output "$work/stream" "$base/ask-ai/helper" >"$work/times" || fail "POST /ask-ai/helper did not reach Agno's stand-in"
got="$(head -n 1 "$work/stream" | sed 's/^data: //')"
[ "$(jq -r .path <<<"$got")" = /ask/helper/agui ] || fail "/ask-ai/helper reached $(jq -r .path <<<"$got"), not /ask/helper/agui"
[ "$(jq -r .authorization <<<"$got")" = 'Bearer the-note' ] || fail "the run note did not reach Agno"
[ "$(jq -r .cookie <<<"$got")" = null ] || fail "the ERP's session cookie reached Agno"
[ "$(jq -r .body <<<"$got")" = "$run" ] || fail "the run did not reach Agno as it was sent"
read -r first total <"$work/times"
awk -v first="$first" -v total="$total" 'BEGIN { exit !(first < 1 && total >= 2) }' \
    || fail "the stream was held: first byte after ${first}s, the end after ${total}s"
echo "ok: POST /ask-ai/helper reaches Agno's /ask/helper/agui with its note and body, no cookie, and streams (first part ${first}s, end ${total}s)"

status="$(curl -sS -o /dev/null --write-out '%{http_code}' "$base/ask-ai/helper")"
[ "$status" = 403 ] || fail "GET /ask-ai/helper answered $status, not 403"
echo "ok: only a POST reaches Agno"

for ask in /ask-ai/helper/more /ask-ai/hel.per /ask-ai; do
    reaches "$ask" "$ask" >/dev/null
    echo "ok: $ask goes to the ERP, not Agno"
done

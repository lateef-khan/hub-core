#!/usr/bin/env bash
# Runs the built image with a throwaway Postgres on an internal Docker network (no internet, no real key)
# and checks what the AgentOS with no agent does: it refuses to start without its key and names it, it
# answers /health, a protected route needs the key, it makes its agno_* tables in the database, and it sends
# its traces to an OTLP/HTTP collector with a Basic sign-in.
# Needs docker.
#
#   agno-image/test/test.sh <image>
set -euo pipefail

image="${1:?usage: test.sh <image>}"
name="hub-agno-test-$$"
key=test-key
# pgvector/pgvector:pg16 is the base of hub-postgres (postgres-image/Dockerfile).
postgres_image=pgvector/pgvector:pg16
database_url="postgres://agno:agno@$name-db:5432/agno"

cleanup() {
    docker rm -f "$name" "$name-db" "$name-otlp" >/dev/null 2>&1 || true
    docker network rm "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
pass() { echo "OK: $*"; }
step() { echo "== $*"; }

# GET a path of the AgentOS from inside its container (the network has no way out to the host), with the
# key when one is given. Prints the status code on the first line, then the body.
get() {
    docker exec "$name" python -c '
import sys, urllib.error, urllib.request
headers = {"Authorization": "Bearer " + sys.argv[2]} if len(sys.argv) > 2 else {}
try:
    answer = urllib.request.urlopen(urllib.request.Request("http://localhost:7777" + sys.argv[1], headers=headers), timeout=5)
except urllib.error.HTTPError as error:
    answer = error
print(answer.status)
print(answer.read().decode())
' "$@"
}

docker network create --internal "$name" >/dev/null
docker run -d --name "$name-db" --network "$name" \
    -e POSTGRES_USER=agno -e POSTGRES_PASSWORD=agno -e POSTGRES_DB=agno "$postgres_image" >/dev/null
for _ in $(seq 60); do
    if docker exec "$name-db" pg_isready -q -U agno -d agno; then break; fi
    sleep 1
done
docker exec "$name-db" pg_isready -q -U agno -d agno || fail "Postgres did not start"

step "It refuses to start without OS_SECURITY_KEY, and names it"
if output="$(timeout 60 docker run --rm --network "$name" -e "AGNO_DATABASE_URL=$database_url" "$image" 2>&1)"; then
    fail "the container started without OS_SECURITY_KEY"
fi
[[ "$output" == *"OS_SECURITY_KEY is not set"* ]] || fail "the failed start does not name OS_SECURITY_KEY: $output"
pass "no key, no start"

step "Start"
docker run -d --name "$name" --network "$name" \
    -e "OS_SECURITY_KEY=$key" -e "AGNO_DATABASE_URL=$database_url" "$image" >/dev/null
for _ in $(seq 60); do
    if [ "$(get /health 2>/dev/null | head -1)" = 200 ]; then break; fi
    sleep 1
done
[ "$(get /health | head -1)" = 200 ] || fail "the AgentOS does not answer /health: $(docker logs "$name" 2>&1 | tail -20)"
pass "/health is 200"

step "A protected route needs the key"
[ "$(get /agents | head -1)" = 401 ] || fail "GET /agents without the key: $(get /agents)"
[ "$(get /agents wrong-key | head -1)" = 401 ] || fail "GET /agents with a wrong key: $(get /agents wrong-key)"
answer="$(get /agents "$key")"
[ "$(head -1 <<<"$answer")" = 200 ] || fail "GET /agents with the key: $answer"
[ "$(tail -n +2 <<<"$answer")" = "[]" ] || fail "GET /agents lists agents; the image has none: $answer"
pass "401 without the key, 200 and no agents with it"

step "It made its tables in the database"
tables="$(docker exec "$name-db" psql -U agno -d agno -tAc "select count(*) from pg_tables where tablename like 'agno\_%'")"
[ "$tables" -gt 0 ] || fail "no agno_* table in the database"
pass "$tables agno_* tables"

step "It sends its traces to the OTLP endpoint, with the Basic sign-in"
# A fake collector: it prints the path and the Authorization header of each POST, and answers 200.
docker run -d --name "$name-otlp" --network "$name" --entrypoint python "$image" -u -c '
import http.server
class Collector(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        print(self.path, self.headers.get("Authorization"))
        self.send_response(200)
        self.end_headers()
http.server.HTTPServer(("0.0.0.0", 4318), Collector).serve_forever()
' >/dev/null
# A span made in a process that loads the app with the OTEL settings, as the container does at start.
docker exec -w /srv/agno -e "OTEL_EXPORTER_OTLP_ENDPOINT=http://$name-otlp:4318" \
    -e OTEL_BASIC_AUTH_USERNAME=Aladdin -e "OTEL_BASIC_AUTH_PASSWORD=open sesame" "$name" python -c '
from opentelemetry import trace
import app.main
trace.get_tracer("test").start_span("probe").end()
trace.get_tracer_provider().force_flush()
'
# "Aladdin:open sesame" is the example of RFC 7617, section 2.
expected="/v1/traces Basic QWxhZGRpbjpvcGVuIHNlc2FtZQ=="
[ "$(docker logs "$name-otlp" 2>/dev/null | head -1)" = "$expected" ] \
    || fail "the collector did not get the trace with the sign-in: $(docker logs "$name-otlp" 2>&1 | tail -20)"
pass "the trace reached /v1/traces with the Basic sign-in"

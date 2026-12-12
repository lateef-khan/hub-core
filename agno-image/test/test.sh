#!/usr/bin/env bash
set -euo pipefail

image="${1:?usage: test.sh <image>}"
name="hub-agno-test-$$"
test_dir="$(cd "$(dirname "$0")" && pwd)"
erp_seed="$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
other_seed="$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
agno_seed="$(head -c 32 /dev/urandom | base64 -w0)"
postgres_image=pgvector/pgvector:pg16
database_url="postgres://agno:agno@$name-db:5432/agno"

cleanup() {
    docker rm -f "$name" "$name-db" "$name-otlp" "$name-agents" "$name-model" "$name-erp" >/dev/null 2>&1 || true
    docker network rm "$name" >/dev/null 2>&1 || true
    docker rmi "$name-company" "$name-erp" "ghcr.io/lateef-khan/hub-agno:$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
pass() { echo "OK: $*"; }
step() { echo "== $*"; }

get() {
    get_from "$name" "$@"
}

get_from() {
    local container="$1"
    shift
    docker exec "$container" python -c '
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

note() {
    docker exec "$3" python -c '
import json, sys, time
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
claims = {"sub": "alice@example.com", "act": {"sub": "test-agent"}, "kind": "person", "aud": "hub-agno",
          "scopes": ["agents:run"], "iat": int(time.time()), "exp": int(time.time()) + 300}
claims.update(json.loads(sys.argv[2]))
print(jwt.encode(claims, Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sys.argv[1])), algorithm="EdDSA"))
' "$1" "$2"
}

erp_public_key="$(docker run --rm --network none --entrypoint python "$image" -c '
import sys
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sys.argv[1])).public_key()
print(key.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH).decode())
' "$erp_seed")"

docker network create --internal "$name" >/dev/null
docker run -d --name "$name-db" --network "$name" \
    -e POSTGRES_USER=agno -e POSTGRES_PASSWORD=agno -e POSTGRES_DB=agno "$postgres_image" >/dev/null
for _ in $(seq 60); do
    if docker exec "$name-db" pg_isready -q -U agno -d agno; then break; fi
    sleep 1
done
docker exec "$name-db" pg_isready -q -U agno -d agno || fail "Postgres did not start"

step "It refuses to start without JWT_VERIFICATION_KEY, and names it"
if output="$(timeout 60 docker run --rm --network "$name" -e "AGNO_DATABASE_URL=$database_url" "$image" 2>&1)"; then
    fail "the container started without JWT_VERIFICATION_KEY"
fi
[[ "$output" == *"JWT_VERIFICATION_KEY is not set"* ]] || fail "the failed start does not name JWT_VERIFICATION_KEY: $output"
pass "no key, no start"

step "Start"
docker run -d --name "$name" --network "$name" \
    -e "JWT_VERIFICATION_KEY=$erp_public_key" -e "AGNO_DATABASE_URL=$database_url" "$image" >/dev/null
for _ in $(seq 60); do
    if [ "$(get /health 2>/dev/null | head -1)" = 200 ]; then break; fi
    sleep 1
done
[ "$(get /health | head -1)" = 200 ] || fail "the AgentOS does not answer /health: $(docker logs "$name" 2>&1 | tail -20)"
pass "/health is 200"

step "A protected route takes only a note the ERP's key signed"
[ "$(get /agents | head -1)" = 401 ] || fail "GET /agents with no sign-in: $(get /agents)"
[ "$(get /agents a-shared-key | head -1)" = 401 ] || fail "GET /agents with a shared key: $(get /agents a-shared-key)"
forged="$(note "$other_seed" '{}' "$name")"
[ "$(get /agents "$forged" | head -1)" = 401 ] || fail "GET /agents with a note another key signed: $(get /agents "$forged")"
run_note="$(note "$erp_seed" '{}' "$name")"
[ "$(get /agents "$run_note" | head -1)" = 403 ] || fail "GET /agents with the ERP's run note: $(get /agents "$run_note")"
answer="$(get /agents "$(note "$erp_seed" '{"scopes": ["agents:read"]}' "$name")")"
[ "$(head -1 <<<"$answer")" = 200 ] || fail "GET /agents with a note of the read scope: $answer"
[ "$(tail -n +2 <<<"$answer")" = "[]" ] || fail "GET /agents lists agents; the image has none: $answer"
pass "401 for no note, a shared key and another key's note; 403 for a run note, which may only run; no agents"

step "It made its tables in the database"
tables="$(docker exec "$name-db" psql -U agno -d agno -tAc "select count(*) from pg_tables where tablename like 'agno\_%'")"
[ "$tables" -gt 0 ] || fail "no agno_* table in the database"
pass "$tables agno_* tables"

step "It sends its traces to the OTLP endpoint, with the Basic sign-in"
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
docker exec -w /srv/agno -e "OTEL_EXPORTER_OTLP_ENDPOINT=http://$name-otlp:4318" \
    -e OTEL_BASIC_AUTH_USERNAME=Aladdin -e "OTEL_BASIC_AUTH_PASSWORD=open sesame" "$name" python -c '
from opentelemetry import trace
import app.main
trace.get_tracer("test").start_span("probe").end()
trace.get_tracer_provider().force_flush()
'
expected="/v1/traces Basic QWxhZGRpbjpvcGVuIHNlc2FtZQ=="
[ "$(docker logs "$name-otlp" 2>/dev/null | head -1)" = "$expected" ] \
    || fail "the collector did not get the trace with the sign-in: $(docker logs "$name-otlp" 2>&1 | tail -20)"
pass "the trace reached /v1/traces with the Basic sign-in"

step "agent-keys lists each entry whose code uses erp_tools, with no network, database or key"
agents_mount=(-v "$test_dir/agents.json:/srv/agno/agents.json:ro" -v "$test_dir/apps:/srv/agno/apps:ro")
keys="$(docker run --rm --network none "${agents_mount[@]}" "$image" python -m app.agent_keys ERPNEXT_AGENT_AUTH)"
[ "$keys" = $'test-agent ERPNEXT_AGENT_AUTH_TEST_AGENT\ntest-flow ERPNEXT_AGENT_AUTH_TEST_FLOW' ] || fail "agent-keys: $keys"
pass "$keys"

step "The import check reads the agents' imports, with no network"
imports="$(docker run --rm --network none "${agents_mount[@]}" "$image" python -m app.import_check)" \
    || fail "python -m app.import_check with the test agents: $imports"
[ "$imports" = "ok: the agents of acme_custom import no ERP code." ] || fail "app.import_check: $imports"
pass "$imports"

step "The check imports the agents and builds the app, with no network"
check="$(docker run --rm --network none "${agents_mount[@]}" "$image" python -m app.check)" \
    || fail "python -m app.check with the test agents"
[ "$check" = $'The AgentOS builds with 1 agents, 1 workflows.\nagent test-agent\nworkflow test-flow' ] \
    || fail "app.check must name each agent and workflow by its name: $check"
pass "the app builds, and names test-agent and test-flow"

step "Agents go in only as root"
if output="$(docker run --rm --network none "$image" hub-agno-agents install /tmp 2>&1)"; then
    fail "hub-agno-agents install ran as the agno user"
fi
[[ "$output" == *"runs as root"* ]] || fail "the refusal does not say install runs as root: $output"
pass "install as agno stops, and says it runs as root"

step "The company's Agno Dockerfile, as copier writes it, builds on the image from a fake ERP image's export"
docker tag "$image" "ghcr.io/lateef-khan/hub-agno:$name"
docker build --quiet --tag "$name-erp" --file - "$test_dir" >/dev/null <<DOCKERFILE
FROM $image
USER root
RUN mkdir -p /home/agno/bench/env/bin /opt/fake-erp/hub_erp/ai_agents \
    && ln -s /usr/local/bin/python /home/agno/bench/env/bin/python \
    && touch /opt/fake-erp/hub_erp/__init__.py /opt/fake-erp/hub_erp/ai_agents/__init__.py
COPY fake_erp_export.py /opt/fake-erp/hub_erp/ai_agents/export.py
COPY agents.json /opt/fake-erp/fixtures/agents.json
COPY apps/ /opt/fake-erp/fixtures/apps/
ENV PYTHONPATH=/opt/fake-erp
USER agno
WORKDIR /home/agno/bench
DOCKERFILE
company_dir="$test_dir/../../template/{% if 'erpnext' in apps %}erpnext{% endif %}/{% if 'agno' in apps %}agno{% endif %}"
docker build --quiet --provenance=false --sbom=false \
    --build-context "erp=docker-image://$name-erp" \
    --build-arg "HUB_CORE_VERSION=$name" \
    --build-arg HUB_ERP_APPS=acme_custom \
    --file "$company_dir/Dockerfile" \
    --tag "$name-company" \
    "$company_dir" >/dev/null \
    || fail "the company's Agno Dockerfile does not build"
check="$(docker run --rm --network none "$name-company" python -m app.check)"
[ "$check" = $'The AgentOS builds with 1 agents, 1 workflows.\nagent test-agent\nworkflow test-flow' ] \
    || fail "the company image must serve the exported agents: $check"
[ "$(docker run --rm --network none "$name-company" id -un)" = agno ] || fail "the company image does not run as agno"
pass "the build exported, installed and checked the agents; the image serves test-agent and test-flow as agno"

step "A missing ERP key stops the start, and names it"
if output="$(timeout 60 docker run --rm --network "$name" "${agents_mount[@]}" \
    -e "JWT_VERIFICATION_KEY=$erp_public_key" -e "AGNO_DATABASE_URL=$database_url" "$image" 2>&1)"; then
    fail "the container started without ERPNEXT_AGENT_AUTH_TEST_AGENT"
fi
[[ "$output" == *"Not set: ERPNEXT_AGENT_AUTH_TEST_AGENT (the agent test-agent)"* ]] \
    || fail "the failed start does not name ERPNEXT_AGENT_AUTH_TEST_AGENT: $output"
pass "no ERP key, no start"

step "An AG-UI run of the Ask AI agent answers through the ERP's second model server, and its ERP call sends that agent's key and the run's note"
docker run -d --name "$name-model" --network "$name" --network-alias fake-model \
    -v "$test_dir:/test:ro" --entrypoint python "$image" -u /test/fake_model.py >/dev/null
docker run -d --name "$name-erp" --network "$name" --network-alias fake-erp -e "AGNO_SEED=$agno_seed" \
    -v "$test_dir:/test:ro" --entrypoint python "$image" -u /test/fake_erp_mcp.py >/dev/null
for fake in "$name-model 8000" "$name-erp 8080"; do
    read -r container port <<<"$fake"
    for _ in $(seq 30); do
        if docker exec "$container" python -c "import socket; socket.create_connection(('127.0.0.1', $port), 1)" 2>/dev/null; then break; fi
        sleep 1
    done
done
docker run -d --name "$name-agents" --network "$name" "${agents_mount[@]}" \
    -e "JWT_VERIFICATION_KEY=$erp_public_key" -e "AGNO_DATABASE_URL=$database_url" \
    -e ERP_MCP_URL=http://fake-erp:8080/api/v2/mcp -e ERP_URL=http://fake-erp:8080 -e "ERP_SIGNING_KEY=$agno_seed" \
    -e "ERPNEXT_AGENT_AUTH_TEST_AGENT=token t-key:t-secret" -e "ERPNEXT_AGENT_AUTH_TEST_FLOW=token f-key:f-secret" \
    "$image" >/dev/null
for _ in $(seq 60); do
    if [ "$(get_from "$name-agents" /health 2>/dev/null | head -1)" = 200 ]; then break; fi
    sleep 1
done
[ "$(get_from "$name-agents" /health | head -1)" = 200 ] \
    || fail "the AgentOS with the test agent does not answer /health: $(docker logs "$name-agents" 2>&1 | tail -20)"
ag_ui_run() {
    docker exec "$name-agents" python -c '
import json, sys, urllib.error, urllib.request
body = {"threadId": "thread-1", "runId": "run-1", "messages": [{"id": "m-1", "role": "user", "content": "Who is CUST-1?"}],
        "tools": [], "context": [], "state": {}, "forwardedProps": {}}
headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
if sys.argv[1]:
    headers["Authorization"] = "Bearer " + sys.argv[1]
request = urllib.request.Request("http://localhost:7777/ask/test-agent/agui", data=json.dumps(body).encode(), headers=headers)
try:
    answer = urllib.request.urlopen(request, timeout=60)
except urllib.error.HTTPError as error:
    print(error.status)
    sys.exit()
events = [json.loads(line[6:]) for line in answer.read().decode().splitlines() if line.startswith("data: ")]
print(answer.status)
print(" ".join(event["type"] for event in events if event["type"].startswith("RUN_")))
print("".join(event.get("delta", "") for event in events if event["type"] == "TEXT_MESSAGE_CONTENT"))
' "$1"
}
[ "$(ag_ui_run "" | head -1)" = 401 ] || fail "an AG-UI run with no note: $(ag_ui_run "")"
[ "$(ag_ui_run "$(note "$erp_seed" '{"thread": "thread-1", "run": "run-2"}' "$name-agents")" | head -1)" = 403 ] \
    || fail "an AG-UI run with a note for another run must get 403"
run_note="$(note "$erp_seed" '{"thread": "thread-1", "run": "run-1"}' "$name-agents")"
answer="$(ag_ui_run "$run_note")"
[ "$(head -1 <<<"$answer")" = 200 ] || fail "the run: $answer $(docker logs "$name-agents" 2>&1 | tail -20)"
[ "$(sed -n 2p <<<"$answer")" = "RUN_STARTED RUN_FINISHED" ] || fail "the run's events: $answer"
[ "$(sed -n 3p <<<"$answer")" = "The ERP says: CUST-1 is the customer Acme Test." ] \
    || fail "the run's answer has not the ERP tool's answer: $answer"
[ "$(ag_ui_run "$run_note" | head -1)" = 403 ] || fail "a run note must start its run only once"
pass "401 with no note, 403 with a note for another run; with the ERP's note for this run the run streams the ERP tool's answer, once"
[ "$(docker logs "$name-erp" 2>/dev/null | grep '^Model servers:' | sort -u)" = "Model servers: read with Agno's note" ] \
    || fail "Agno must read the model servers with a note its own key signed: $(docker logs "$name-erp" 2>&1 | tail -20)"
pass "Agno read the model servers with its own key, and the run went on to the second server when the first was down"
[ "$(docker logs "$name-model" 2>/dev/null | sort -u)" = "Tools: get_document" ] \
    || fail "the model must be offered get_document only: $(docker logs "$name-model" 2>&1 | tail -20)"
pass "the model is offered only the tool erp_tools names"
[ "$(docker logs "$name-erp" 2>/dev/null | grep '^Authorization:' | sort -u)" = "Authorization: token t-key:t-secret" ] \
    || fail "every ERP call must send the agent's key: $(docker logs "$name-erp" 2>&1 | tail -20)"
pass "every ERP call sent ERPNEXT_AGENT_AUTH_TEST_AGENT"
[ "$(docker logs "$name-erp" 2>/dev/null | grep '^Tool call run note:' | sort -u)" = "Tool call run note: $run_note" ] \
    || fail "the tool call must send the run's note: $(docker logs "$name-erp" 2>&1 | tail -20)"
pass "the tool call sent the run's note in X-Hub-Run-Note"

step "An ERP job runs the workflow test-flow by its id, at once and in the background, with the job's note"
workflow_run() {
    docker exec "$name-agents" python -c '
import json, sys, time, urllib.error, urllib.parse, urllib.request, uuid
note, background = sys.argv[1], sys.argv[2] == "background"
session = str(uuid.uuid4())
def call(method, path, form=None):
    data = urllib.parse.urlencode(form).encode() if form else None
    request = urllib.request.Request("http://localhost:7777" + path, data=data, method=method,
                                     headers={"Authorization": "Bearer " + note})
    try:
        answer = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as error:
        return error.status, {}
    body = answer.read()
    return answer.status, json.loads(body) if body else {}
form = {"message": "Who is CUST-1?", "stream": "false", "session_id": session, "background": str(background).lower()}
status, run = call("POST", "/workflows/test-flow/runs", form)
if background and status == 202:
    for _ in range(60):
        status, run = call("GET", f"/sessions/{session}/runs/{run.get("run_id")}")
        if run.get("status") not in ("PENDING", "RUNNING"):
            break
        time.sleep(1)
print(status, run.get("status"))
print(run.get("content"))
print(call("DELETE", f"/sessions/{session}")[0])
' "$1" "$2"
}
job_note="$(note "$erp_seed" '{"sub": "job:acme.jobs.mail.run", "kind": "job", "scopes": ["workflows:test-flow:run", "sessions:read", "sessions:delete"]}' "$name-agents")"
[ "$(workflow_run "$run_note" now | head -1)" = "403 None" ] || fail "an Ask AI note ran a workflow: $(workflow_run "$run_note" now)"
expected=$'200 COMPLETED\nThe ERP says: CUST-1 is the customer Acme Test.\n204'
answer="$(workflow_run "$job_note" now)"
[ "$answer" = "$expected" ] || fail "the workflow at once: $answer $(docker logs "$name-agents" 2>&1 | tail -20)"
answer="$(workflow_run "$job_note" background)"
[ "$answer" = "$expected" ] || fail "the workflow in the background, polled: $answer $(docker logs "$name-agents" 2>&1 | tail -20)"
pass "403 for an Ask AI note; with the job's note the workflow answers at once and in the background, and its session is deleted"
[ "$(docker logs "$name-erp" 2>/dev/null | grep -c "^Tool call run note: $job_note\$")" = 2 ] \
    || fail "each workflow run's ERP call must send the job's note: $(docker logs "$name-erp" 2>&1 | tail -20)"
pass "each workflow run's ERP call sent the job's note in X-Hub-Run-Note"
[ "$(docker logs "$name-erp" 2>/dev/null | grep '^Authorization:' | sort -u)" \
    = $'Authorization: token f-key:f-secret\nAuthorization: token t-key:t-secret' ] \
    || fail "the workflow's inner agent must send the workflow's key: $(docker logs "$name-erp" 2>&1 | tail -20)"
pass "the workflow's inner agent sent ERPNEXT_AGENT_AUTH_TEST_FLOW"

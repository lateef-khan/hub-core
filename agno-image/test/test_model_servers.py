"""The company's model: Agno reads the model servers from the ERP with a note its own key signed, keeps the last list
when a read fails, asks the servers in order and goes to the next when one is down, with each agent's effort
(docs/erp-app/ai-settings.md). The fallback rule is Agno's own (agno/models/fallback.py): a 5xx, a 429
or no answer goes to the next server; a refused key does not."""

import base64
import http.server
import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
import jwt
import pytest
from agno.agent import Agent
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hub_agno import model_servers
from hub_agno.agent_key_tools import LOADING_ENTRY
from hub_agno.model import company_model
from hub_agno.types.call_error import CallError
from hub_agno.types.loading_entry import LoadingEntry
from hub_agno.types.model_server import ModelServer
from hub_agno.types.model_settings import ModelSettings

SEED = base64.b64encode(b"s" * 32).decode()
KEY = Ed25519PrivateKey.from_private_bytes(b"s" * 32)
ERP = "http://erp.test"
METHOD = f"{ERP}/api/method/hub_erp.ai_settings.model_servers.model_servers"
SETTINGS = {
	"servers": [
		{"address": "https://first.test/v1", "key": "sk-first", "model": "big"},
		{"address": "http://local.test/v1", "key": "", "model": "small"},
	],
	"efforts": {"mail-drafter": "high"},
}


@pytest.fixture(autouse=True)
def no_settings() -> Iterator[None]:
	model_servers.keep_settings(ModelSettings())
	yield
	model_servers.keep_settings(ModelSettings())


def erp(status: int = 200, body: object = None, seen: list[httpx.Request] | None = None) -> httpx.Client:
	def answer(request: httpx.Request) -> httpx.Response:
		if seen is not None:
			seen.append(request)

		return httpx.Response(status, json={"message": SETTINGS} if body is None else body)

	return httpx.Client(transport=httpx.MockTransport(answer))


def test_the_read_is_signed_with_agnos_key_for_the_erp_and_runs_out_within_a_minute() -> None:
	seen: list[httpx.Request] = []

	model_servers.read_settings(erp(seen=seen), ERP, model_servers.signing_key(SEED))

	[request] = seen
	claims = jwt.decode(
		request.headers["X-Hub-Agno-Note"], KEY.public_key(), algorithms=["EdDSA"], audience="hub-erp"
	)
	assert (str(request.url), claims["sub"]) == (METHOD, "agno")
	assert 0 < claims["exp"] - int(time.time()) <= 60


def test_the_servers_come_in_the_erps_order_with_their_keys_and_efforts() -> None:
	settings = model_servers.read_settings(erp(), ERP, KEY)

	assert [(server.address, server.key, server.model) for server in settings.servers] == [
		("https://first.test/v1", "sk-first", "big"),
		("http://local.test/v1", "", "small"),
	]
	assert settings.efforts == {"mail-drafter": "high"}


def test_a_refused_read_names_the_status_and_never_a_key() -> None:
	with pytest.raises(CallError, match="HTTP 401") as raised:
		model_servers.read_settings(erp(401, {"exc_type": "AuthenticationError"}), ERP, KEY)

	assert "sk-" not in str(raised.value)


def test_an_answer_of_another_shape_is_refused_without_its_values() -> None:
	body = {"message": {"servers": [{"address": "https://first.test/v1", "key": "sk-first"}]}}

	with pytest.raises(CallError, match="servers.0.model") as raised:
		model_servers.read_settings(erp(body=body), ERP, KEY)

	assert "sk-first" not in str(raised.value)


def test_a_failed_read_keeps_the_last_servers() -> None:
	model_servers.read_once(erp(), ERP, KEY)
	model_servers.read_once(erp(502, {}), ERP, KEY)

	assert [server.model for server in model_servers.current_settings().servers] == ["big", "small"]


def test_a_seed_that_is_not_32_bytes_of_base64_stops_and_names_the_setting() -> None:
	with pytest.raises(SystemExit, match="ERP_SIGNING_KEY"):
		model_servers.signing_key("not a key")


class FakeServer(http.server.BaseHTTPRequestHandler):
	"""An OpenAI-compatible server on 127.0.0.1 that answers with `status`, and keeps each request it got."""

	status = 200
	requests: list[dict]

	def do_POST(self) -> None:
		request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
		self.requests.append({**request, "authorization": self.headers.get("Authorization")})
		reply = {
			"id": "fake",
			"object": "chat.completion",
			"created": 0,
			"model": request["model"],
			"choices": [
				{"index": 0, "message": {"role": "assistant", "content": "hello"}, "finish_reason": "stop"}
			],
			"usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
		}
		body = json.dumps(reply if self.status == 200 else {"error": {"message": "no"}}).encode()
		self.send_response(self.status)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *_args: object) -> None:
		return


@contextmanager
def model_server(status: int) -> Iterator[tuple[str, list[dict]]]:
	requests: list[dict] = []
	handler = type("Server", (FakeServer,), {"status": status, "requests": requests})
	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
	thread = threading.Thread(target=server.serve_forever, daemon=True)
	thread.start()

	try:
		yield f"http://127.0.0.1:{server.server_port}/v1", requests
	finally:
		server.shutdown()
		server.server_close()


def servers(*rows: tuple[str, str, str], efforts: dict[str, str] | None = None) -> None:
	model_servers.keep_settings(
		ModelSettings(
			servers=tuple(ModelServer(address=a, key=k, model=m) for a, k, m in rows), efforts=efforts or {}
		)
	)


def agent_of(entry: str | None = None) -> Agent:
	"""An agent whose model was made while the loader imported `entry`, as an agent file's import does."""
	token = LOADING_ENTRY.set(LoadingEntry(entry)) if entry else None

	try:
		return Agent(id=entry or "agent", model=company_model(), retries=0)
	finally:
		if token:
			LOADING_ENTRY.reset(token)


def test_a_server_that_fails_goes_to_the_next_one_in_order() -> None:
	with model_server(503) as (down, down_requests), model_server(200) as (up, up_requests):
		servers((down, "sk-down", "big"), (up, "sk-up", "small"))

		answer = agent_of().run("hi")

	assert answer.content == "hello"
	assert down_requests and down_requests[0]["model"] == "big"
	assert [(r["model"], r["authorization"]) for r in up_requests] == [("small", "Bearer sk-up")]


def test_a_refused_key_is_not_skipped() -> None:
	with model_server(401) as (refused, _), model_server(200) as (up, up_requests):
		servers((refused, "sk-bad", "big"), (up, "sk-up", "small"))

		answer = agent_of().run("hi")

	assert answer.status.value == "ERROR"
	assert up_requests == []


def test_each_call_reads_the_latest_list_so_a_change_needs_no_restart() -> None:
	with model_server(200) as (first, first_requests), model_server(200) as (second, second_requests):
		agent = agent_of()
		servers((first, "sk-1", "big"))
		agent.run("hi")
		servers((second, "sk-2", "small"))
		agent.run("hi")

	assert (len(first_requests), len(second_requests)) == (1, 1)


def test_the_agents_effort_goes_to_every_server_and_an_agent_with_none_sends_none() -> None:
	with model_server(503) as (down, down_requests), model_server(200) as (up, up_requests):
		servers((down, "", "big"), (up, "", "small"), efforts={"mail-drafter": "high"})

		agent_of("mail-drafter").run("hi")
		agent_of("helper").run("hi")

	assert [r.get("reasoning_effort") for r in down_requests[:1] + up_requests] == ["high", "high", None]


def test_with_no_server_a_run_fails_and_says_where_to_add_one() -> None:
	answer = agent_of().run("hi")

	assert answer.status.value == "ERROR"
	assert "AI Settings" in str(answer.content)

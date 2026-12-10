# License: MIT
"""A real AgentOS (Agno 3.3.0) on 127.0.0.1 for the client's tests, signed in as the Hub's is: only a note the test's
key signed (agno-image/app/company_agents.py, `build_agent_os`). Its database is SQLite in a temporary folder.

The agent `helper` asks a fake OpenAI-compatible model, which calls the tool `order_status` once and then answers
`ANSWER` as JSON. The workflows are the cases the client must tell apart: `echo` answers its input, `skipped` keeps
Agno's default of skipping a failed step, `fails` fails its run, `slow` takes SLOW_SECONDS, `waits` waits for a yes.
`echo-items` lists ITEMS, the inputs of the items runs of `echo`: the second is not JSON, so `echo` fails on it.
"""

import asyncio
import http.server
import json
import socket
import threading
import time
from pathlib import Path

import uvicorn
from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.models.openai.like import OpenAILike
from agno.os import AgentOS
from agno.os.authz import Authorization
from agno.workflow import HumanReview, Step, StepInput, StepOutput, Workflow
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hub_erp.ai_agents import run_note

KEY = Ed25519PrivateKey.from_private_bytes(b"l" * 32)
ANSWER = {"order": "1001", "status": "shipped"}
SLOW_SECONDS = 4
ITEMS = [{"order": "1"}, "not json", {"order": "3"}]


def free_port() -> int:
	with socket.socket() as probe:
		probe.bind(("127.0.0.1", 0))
		return probe.getsockname()[1]


class FakeModel(http.server.BaseHTTPRequestHandler):
	def do_POST(self) -> None:
		request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))

		if any(message["role"] == "tool" for message in request["messages"]):
			message = {"role": "assistant", "content": json.dumps(ANSWER)}
		else:
			call = {"name": "order_status", "arguments": json.dumps({"order": "1001"})}
			message = {
				"role": "assistant",
				"content": None,
				"tool_calls": [{"id": "call-1", "type": "function", "function": call}],
			}

		body = json.dumps(
			{
				"id": "fake",
				"object": "chat.completion",
				"created": 0,
				"model": request["model"],
				"choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
				"usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
			}
		).encode()
		self.send_response(200)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *_args) -> None:
		pass


def order_status(order: str) -> str:
	"""Return the status of an order."""
	return f"Order {order} is shipped."


def echo(step_input: StepInput) -> StepOutput:
	return StepOutput(content={"you_sent": json.loads(step_input.input)})


def list_items(step_input: StepInput) -> StepOutput:
	return StepOutput(content={"items": ITEMS})


def refuse(step_input: StepInput) -> StepOutput:
	raise RuntimeError("the mail server said no")


async def wait(step_input: StepInput) -> StepOutput:
	await asyncio.sleep(SLOW_SECONDS)
	return StepOutput(content={"waited": True})


def once(name: str, executor, **review) -> Step:
	"""A step with Hub Core's rule for a workflow the ERP calls: run once, and fail the run on an error."""
	return Step(
		name=name, executor=executor, max_retries=0, human_review=HumanReview(on_error="fail", **review)
	)


class LabAgentOS:
	def __init__(self, folder: Path, key: Ed25519PrivateKey = KEY):
		self.model = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
		threading.Thread(target=self.model.serve_forever, daemon=True).start()
		helper = Agent(
			id="helper",
			model=OpenAILike(
				id="fake", api_key="fake", base_url=f"http://127.0.0.1:{self.model.server_port}/v1"
			),
			tools=[order_status],
		)
		workflows = [
			Workflow(id="echo", name="echo", steps=[once("echo", echo)]),
			Workflow(id="echo-items", name="echo-items", steps=[once("list", list_items)]),
			Workflow(id="skipped", name="skipped", steps=[Step(name="send", executor=refuse)]),
			Workflow(id="fails", name="fails", steps=[once("send", refuse)]),
			Workflow(id="slow", name="slow", steps=[once("wait", wait)]),
			Workflow(id="waits", name="waits", steps=[once("echo", echo, requires_confirmation=True)]),
		]
		agent_os = AgentOS(
			id="hub-agno",
			db=SqliteDb(db_file=str(folder / "agno.db")),
			agents=[helper],
			workflows=workflows,
			authorization=Authorization(
				verification_keys=[run_note.public_key_line(key)],
				algorithm="EdDSA",
				verify_audience=True,
				audience="hub-agno",
			),
			telemetry=False,
		)
		port = free_port()
		self.url = f"http://127.0.0.1:{port}"
		self.server = uvicorn.Server(
			uvicorn.Config(agent_os.get_app(), host="127.0.0.1", port=port, log_level="warning")
		)
		threading.Thread(target=self.server.run, daemon=True).start()

		while not self.server.started:
			time.sleep(0.05)

	def note(self, agent: str, scopes: list[str], key: Ed25519PrivateKey = KEY) -> str:
		return run_note.make_job_note(
			key, job="acme.jobs.mail.run", agent=agent, scopes=scopes, seconds=300, now=time.time()
		)

	def close(self) -> None:
		self.server.should_exit = True
		self.model.shutdown()

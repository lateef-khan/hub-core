# License: MIT
"""A client of one agent or one workflow of the Hub's AgentOS, by its id, on Agno's own client (`agno.client`).

    reply = AgnoAgent(url, note, "helper").ask("Where is order 1001?", output_schema=OrderAnswer)
    reply = AgnoWorkflow(url, note, "mail-drafter").run(EmailInput(...))
    chats = AgnoChats(url, note, "helper", "alice@example.com").list(limit=30)

The run note (`ai_agents/run_note.py`) is the sign-in; its scopes are `scopes(id)`. Each question is one run in a new
session: it starts in the background, is polled, and is cancelled at the time limit, because a call that gives up does
not stop a run. The session is deleted at the end, so the question does not stay in Agno. Why each step is there, as a
lab on Agno 3.3.0 proved it: docs/agno/erp-client.md.
"""

import asyncio
import json
import time
import uuid
from collections.abc import Awaitable, Callable, Iterator
from typing import ClassVar

import httpx
from agno.client import AgentOSClient
from agno.db.base import SessionType
from agno.exceptions import RemoteServerUnavailableError
from agno.utils.http import aclose_default_clients
from pydantic import BaseModel, ValidationError

from hub_erp.external_api.agno.types.agno_error import AgnoError
from hub_erp.external_api.agno.types.chat_message import ChatMessage
from hub_erp.external_api.agno.types.old_chat import OldChat
from hub_erp.external_api.types.agent_reply import AgentReply

POLL_SECONDS = 2.0
AGENT_ANSWER_SECONDS = 240
WORKFLOW_ANSWER_SECONDS = 300
CANCEL_SECONDS = 20.0
STARTED = ("PENDING", "RUNNING")
SESSION_SCOPES = ["sessions:read", "sessions:delete"]
PAGE_REFERENCE_START = "<additional context>"


def _call[T](make: Callable[[], Awaitable[T]]) -> T:
	"""Make one call. Agno's client is async only, and keeps one connection pool per process that breaks in the next
	event loop: the pool is closed at the end of each call."""

	async def call() -> T:
		try:
			return await make()
		finally:
			await aclose_default_clients()

	try:
		return asyncio.run(call())
	except RemoteServerUnavailableError:
		raise AgnoError("Agno could not be reached, or did not answer in time") from None
	except httpx.HTTPStatusError as error:
		raise AgnoError(
			f"Agno answered HTTP {error.response.status_code} to {error.request.method} {error.request.url.path}"
		) from None
	except httpx.HTTPError as error:
		raise AgnoError(f"Agno could not be reached ({type(error).__name__})") from None


class _AgnoRuns:
	"""What an agent's run and a workflow's run share: the sign-in, the time limit, the poll and the clean-up."""

	def __init__(self, url: str, note: str, *, answer_seconds: float, call_seconds: float):
		self.client = AgentOSClient(url, timeout=call_seconds)
		self.headers = {"Authorization": f"Bearer {note}"}
		self.answer_seconds = answer_seconds

	def _run(self, start: Callable[[str], Awaitable], cancel: Callable[[str], Awaitable]):
		"""Start a run in a new session, wait for its end, and delete the session. Return the ended run."""
		session_id = str(uuid.uuid4())
		run_id = _call(lambda: start(session_id)).run_id

		try:
			run = self._wait(session_id, run_id, cancel)
		finally:
			self._forget(session_id)

		if run.status == "ERROR":
			raise AgnoError(f"the run failed: {run.content or 'no reason given'}")

		if run.status != "COMPLETED":
			raise AgnoError(f"the run ended {run.status}")

		return run

	def _wait(self, session_id: str, run_id: str, cancel: Callable[[str], Awaitable]):
		"""Poll the run until it ends. A crashed AgentOS leaves a run RUNNING for ever, so the time limit ends it."""
		deadline = time.monotonic() + self.answer_seconds

		while True:
			run = self._get_run(session_id, run_id)

			if run.status == "PAUSED":
				self._cancel(cancel, session_id, run_id)
				raise AgnoError("the run waits for a person's yes, which a background run cannot give")

			if run.status not in STARTED:
				return run

			if time.monotonic() >= deadline:
				self._cancel(cancel, session_id, run_id)
				raise AgnoError(f"no answer from Agno in {self.answer_seconds:g} s")

			time.sleep(POLL_SECONDS)

	def _get_run(self, session_id: str, run_id: str):
		return _call(lambda: self.client.get_session_run(session_id, run_id, headers=self.headers))

	def _cancel(self, cancel: Callable[[str], Awaitable], session_id: str, run_id: str) -> None:
		"""Ask Agno to stop the run, and wait up to CANCEL_SECONDS for its end. An agent stops at its next model turn;
		a code step runs to its end and then saves its run and session again, so the session is deleted only after
		that. A crashed AgentOS keeps the run RUNNING, so the wait ends at CANCEL_SECONDS."""
		try:
			_call(lambda: cancel(run_id))
		except AgnoError:
			pass

		deadline = time.monotonic() + CANCEL_SECONDS

		while time.monotonic() < deadline:
			try:
				if self._get_run(session_id, run_id).status not in STARTED:
					return
			except AgnoError:
				return

			time.sleep(POLL_SECONDS)

	def _forget(self, session_id: str) -> None:
		try:
			_call(lambda: self.client.delete_session(session_id, headers=self.headers))
		except AgnoError:
			pass


class AgnoAgent(_AgnoRuns):
	def __init__(
		self,
		url: str,
		note: str,
		agent_id: str,
		*,
		answer_seconds: float = AGENT_ANSWER_SECONDS,
		call_seconds: float = 30,
	):
		super().__init__(url, note, answer_seconds=answer_seconds, call_seconds=call_seconds)
		self.agent_id = agent_id

	@staticmethod
	def scopes(agent_id: str) -> list[str]:
		"""The scopes a run note needs to run the agent `agent_id` through this client."""
		return [f"agents:{agent_id}:run", *SESSION_SCOPES]

	def ask(self, question: str, *, output_schema: type[BaseModel] | None = None) -> AgentReply:
		"""The agent's answer to one question. With `output_schema`, Agno asks the model for that JSON shape and the
		answer is `data`; the caller still checks it."""
		extra = {"output_schema": output_schema} if output_schema else {}
		started = time.monotonic()
		run = self._run(
			lambda session_id: self.client.run_agent(
				self.agent_id, question, session_id=session_id, headers=self.headers, background=True, **extra
			),
			lambda run_id: self.client.cancel_agent_run(self.agent_id, run_id, headers=self.headers),
		)
		tools = [tool.get("tool_name", "") for tool in run.tools or []]

		return _reply(run.content, tools, round(time.monotonic() - started, 1), run.run_id)


class AgnoWorkflow(_AgnoRuns):
	def __init__(
		self,
		url: str,
		note: str,
		workflow_id: str,
		*,
		answer_seconds: float = WORKFLOW_ANSWER_SECONDS,
		call_seconds: float = 30,
	):
		super().__init__(url, note, answer_seconds=answer_seconds, call_seconds=call_seconds)
		self.workflow_id = workflow_id

	@staticmethod
	def scopes(workflow_id: str) -> list[str]:
		"""The scopes a run note needs to run the workflow `workflow_id` through this client."""
		return [f"workflows:{workflow_id}:run", *SESSION_SCOPES]

	def run(self, message: str | BaseModel) -> AgentReply:
		"""The workflow's answer, its last step's content, to one input. A model goes as its JSON, which the AgentOS
		checks against the workflow's `input_schema` (a bad input is HTTP 400)."""
		text = message.model_dump_json() if isinstance(message, BaseModel) else message
		started = time.monotonic()
		run = self._run(
			lambda session_id: self.client.run_workflow(
				self.workflow_id, text, session_id=session_id, headers=self.headers, background=True
			),
			lambda run_id: self.client.cancel_workflow_run(self.workflow_id, run_id, headers=self.headers),
		)

		for step in _steps(run.step_results or []):
			if step.get("success") is False:
				raise AgnoError(
					f"the step {step.get('step_name')} failed: {step.get('error') or step.get('content')}"
				)

		return _reply(run.content, [], round(time.monotonic() - started, 1), run.run_id)


class AgnoChats:
	"""A person's Ask AI chats with one agent. Agno keeps each chat as a session of the person, named by the chat's
	thread. The Hub's AgentOS does not keep people apart (Agno's user isolation is off), so each call asks for the
	person's own sessions and checks the answer: docs/erp-app/ask-ai/agno.md."""

	SCOPES: ClassVar[list[str]] = ["sessions:read"]

	def __init__(self, url: str, note: str, agent_id: str, person: str, *, call_seconds: float = 10):
		self.client = AgentOSClient(url, timeout=call_seconds)
		self.headers = {"Authorization": f"Bearer {note}"}
		self.agent_id = agent_id
		self.person = person

	def list(self, *, limit: int) -> list[OldChat]:
		"""The person's last `limit` chats with the agent, the last one used first."""
		page = _call(
			lambda: self.client.get_sessions(
				session_type=SessionType.AGENT,
				component_id=self.agent_id,
				user_id=self.person,
				limit=limit,
				sort_by="updated_at",
				sort_order="desc",
				headers=self.headers,
			)
		)

		return [
			OldChat(
				id=session.session_id,
				title=_without_reference(session.session_name),
				updated=session.updated_at,
			)
			for session in page.data
			if session.user_id == self.person and session.agent_id == self.agent_id
		]

	def messages(self, thread: str) -> list[ChatMessage]:
		"""The person's questions and the agent's answers in the chat `thread`. A chat of another person or another
		agent is refused."""
		session = _call(
			lambda: self.client.get_session(
				thread, session_type=SessionType.AGENT, user_id=self.person, headers=self.headers
			)
		)

		if session.user_id != self.person or session.agent_id != self.agent_id:
			raise AgnoError(f"the chat {thread} is not the person's chat with {self.agent_id}")

		return _shown(thread, session.chat_history or [])


def _without_reference(text: str) -> str:
	"""A question as the person asked it. Agno stores the question with the page reference added to its end."""
	return text.split(PAGE_REFERENCE_START, 1)[0].rstrip()


def _shown(thread: str, history: list[dict]) -> list[ChatMessage]:
	"""The messages a person sees again: a question or an answer with text, without the page reference Agno added to
	the question. Agno also keeps the system message, the tool calls and their results."""
	shown = []

	for index, message in enumerate(history):
		content = message.get("content")
		if message.get("role") == "user" and isinstance(content, str):
			message = {**message, "content": _without_reference(content)}

		try:
			shown.append(
				ChatMessage.model_validate({**message, "id": message.get("id") or f"{thread}-{index}"})
			)
		except ValidationError:
			continue

	return shown


def _steps(results: list[dict]) -> Iterator[dict]:
	"""Each step's result, and those of the steps inside a Condition, a Router, a Loop or a Parallel."""
	for result in results:
		yield result
		yield from _steps(result.get("steps") or [])


def _reply(content: str | dict | list | None, tools: list[str], seconds: float, run_id: str) -> AgentReply:
	"""The reply to a run that ended well. An empty answer is an error, as it is from Open WebUI."""
	if not content:
		raise AgnoError("the answer is empty")

	if isinstance(content, str):
		return AgentReply(text=content, tools=tools, seconds=seconds, run_id=run_id)

	return AgentReply(text=json.dumps(content), tools=tools, seconds=seconds, data=content, run_id=run_id)

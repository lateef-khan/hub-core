# License: MIT
"""A client of one Open WebUI agent: one question, the agent's final answer, with the agent's own tools run.

TO BE DELETED when Open WebUI goes away: the Open WebUI path that the AI job switch (`ai_jobs/switch.py`) selects.
A job's call to Agno is `ai_jobs/agno_runs.py`.

    with OpenWebUiAgent(url, token, model) as agent:
        reply = agent.ask("Where is order 1001?")

Open WebUI (v0.13.3) runs an agent's tools itself only for a saved chat, a streamed request and the tool ids the
request names: a plain API call gets none of the model's tools. With no `session_id`, the request returns once the
answer is saved in the chat, and Open WebUI offers none of its own built-in tools. So, per question:

    1. (once per client) read the agent's tool ids from its model record, which Hub Core's setup writes
    2. make a chat with the question and an empty reply
    3. ask, streamed, with the chat's ids and the tool ids, and read the stream until it ends or the time is up
    4. read the saved reply: its last `message` item
    5. delete the chat, always

A timeout does not stop Open WebUI's answer, and there is no task to stop: give the agent only tools whose late run
is safe, such as lookups.
"""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Self

import requests
from pydantic import ValidationError

from hub_erp.external_api.open_webui.types.agent_model import AgentModel
from hub_erp.external_api.open_webui.types.created_chat import CreatedChat
from hub_erp.external_api.open_webui.types.open_webui_error import OpenWebUiError
from hub_erp.external_api.open_webui.types.saved_chat import SavedChat
from hub_erp.external_api.types.agent_reply import AgentReply
from hub_erp.shared.http import HttpSession

NO_BACKGROUND_TASKS = {"title_generation": False, "tags_generation": False, "follow_up_generation": False}


class OpenWebUiAgent:
	def __init__(
		self,
		url: str,
		token: str,
		model: str,
		*,
		answer_seconds: float = 240,
		call_seconds: float = 30,
	):
		self.url = url.rstrip("/")
		self.model = model
		self.answer_seconds = answer_seconds
		self.call_seconds = call_seconds
		self.http = HttpSession(_unreached(call_seconds), timeout=call_seconds)
		# The streamed answer is one long POST that must run once: a second would ask the agent again.
		self.once = HttpSession(_unreached(answer_seconds), timeout=answer_seconds, retries=0)
		for http in (self.http, self.once):
			http.headers["Authorization"] = f"Bearer {token}"
		self.tool_ids: list[str] | None = None

	def __enter__(self) -> Self:
		return self

	def __exit__(self, *_exc) -> None:
		self.close()

	def ask(self, question: str, *, response_format: dict | None = None) -> AgentReply:
		"""The agent's answer to one question. `response_format` (such as a JSON schema) goes to the model as given."""
		if self.tool_ids is None:
			self.tool_ids = self._read(
				AgentModel, "GET", "/api/v1/models/model", params={"id": self.model}
			).tool_ids

		user_id, reply_id, now = str(uuid.uuid4()), str(uuid.uuid4()), int(time.time())
		user = {
			"id": user_id,
			"parentId": None,
			"childrenIds": [reply_id],
			"role": "user",
			"content": question,
			"timestamp": now,
			"models": [self.model],
		}
		reply = {
			"id": reply_id,
			"parentId": user_id,
			"childrenIds": [],
			"role": "assistant",
			"content": "",
			"model": self.model,
			"timestamp": now,
			"done": False,
		}
		chat = {
			"title": self.model,
			"models": [self.model],
			"messages": [user, reply],
			"history": {"currentId": reply_id, "messages": {user_id: user, reply_id: reply}},
		}
		chat_id = self._read(CreatedChat, "POST", "/api/v1/chats/new", json={"chat": chat}).id

		try:
			return self._answer(question, chat_id, user, reply_id, response_format)
		finally:
			self._delete(chat_id)

	def close(self) -> None:
		self.http.close()
		self.once.close()

	def _answer(
		self, question: str, chat_id: str, user: dict, reply_id: str, response_format: dict | None
	) -> AgentReply:
		body = {
			"model": self.model,
			"stream": True,
			"chat_id": chat_id,
			"id": reply_id,
			"user_message": user,
			"messages": [{"role": "user", "content": question}],
			"tool_ids": self.tool_ids,
			"background_tasks": NO_BACKGROUND_TASKS,
		}
		if response_format is not None:
			body["response_format"] = response_format

		started = time.monotonic()
		stop = threading.Event()
		pool = ThreadPoolExecutor(max_workers=1)
		try:
			pool.submit(self._complete, body, stop).result(timeout=self.answer_seconds)
		except FutureTimeout as error:
			raise OpenWebUiError(f"no answer from Open WebUI in {self.answer_seconds:g} s") from error
		finally:
			stop.set()
			pool.shutdown(wait=False)
		seconds = round(time.monotonic() - started, 1)

		saved = self._read(SavedChat, "GET", f"/api/v1/chats/{chat_id}").messages.get(reply_id)
		if saved is None:
			raise OpenWebUiError("Open WebUI saved no answer")
		if saved.error:
			raise OpenWebUiError(f"the agent answered with an error: {saved.error_text()}")

		text = saved.text()
		if not text:
			raise OpenWebUiError("the agent's answer is empty")
		return AgentReply(text=text, tools=saved.tool_names(), seconds=seconds)

	def _complete(self, body: dict, stop: threading.Event) -> None:
		response = self._request("POST", "/api/chat/completions", http=self.once, json=body, stream=True)
		try:
			for _ in response.iter_content(chunk_size=None):
				if stop.is_set():
					return
		except requests.RequestException as error:
			raise OpenWebUiError(f"Open WebUI could not be reached ({type(error).__name__})") from error
		finally:
			response.close()

	def _read(self, shape, method: str, path: str, **kwargs):
		response = self._request(method, path, **kwargs)
		try:
			return shape.model_validate_json(response.content)
		except ValidationError as error:
			raise OpenWebUiError(f"Open WebUI's answer to {method} {path} has an unknown shape") from error

	def _request(
		self, method: str, path: str, http: HttpSession | None = None, **kwargs
	) -> requests.Response:
		response = (http or self.http).request(method, f"{self.url}{path}", **kwargs)
		if response.status_code >= 400:
			raise OpenWebUiError(f"Open WebUI answered HTTP {response.status_code} to {method} {path}")
		return response

	def _delete(self, chat_id: str) -> None:
		"""The chat is not needed after: the caller has the answer, the tools it called and any error."""
		try:
			self._request("DELETE", f"/api/v1/chats/{chat_id}")
		except OpenWebUiError:
			pass


def _unreached(seconds: float):
	"""The error of a call that got no answer, for a session whose calls may take `seconds`."""

	def error_of(error: requests.RequestException) -> OpenWebUiError:
		if isinstance(error, requests.Timeout):
			return OpenWebUiError(f"no answer from Open WebUI in {seconds:g} s")

		return OpenWebUiError(f"Open WebUI could not be reached ({type(error).__name__})")

	return error_of

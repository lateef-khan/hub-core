# License: MIT
"""A client of Hub Core's mail server (`ms365-mail-image/`): one MCP session over Streamable HTTP, on one mailbox.

    with Ms365MailClient(url, key, mailbox) as mail:
        labels = mail.call("get-shared-mailbox-message", {"messageId": ..., "select": "categories"}, Labels)

Every call sends the key as `X-Api-Key` and the mailbox as `userId`. The caller names the tool, its arguments and the
pydantic model of its answer; the tools and their arguments are the server's (docs/erp-app/external-api.md). A refused
call (an HTTP error, a JSON-RPC error, a result with `isError`) or an answer of another shape raises Ms365MailError.
The session is closed at the end: each open session is a server process of about 100 MB.
"""

from typing import Self

import requests
from pydantic import BaseModel, ValidationError

from hub_erp import __version__
from hub_erp.external_api.ms365_mail.types.mcp_reply import McpReply
from hub_erp.external_api.ms365_mail.types.ms365_mail_error import Ms365MailError
from hub_erp.shared.http import HttpSession

PROTOCOL_VERSION = "2025-03-26"


class Ms365MailClient:
	def __init__(self, url: str, key: str, mailbox: str, *, seconds: float = 30):
		self.url = url
		self.mailbox = mailbox
		# Each JSON-RPC POST runs once: a tool call can send or move mail. Only the closing DELETE is asked again.
		self.http = HttpSession(_unreached, timeout=seconds)
		self.http.headers.update(
			{
				"X-Api-Key": key,
				"Accept": "application/json, text/event-stream",
				"Content-Type": "application/json",
			}
		)
		self.next_id = 0

	def __enter__(self) -> Self:
		try:
			opened = self._post(
				"initialize",
				{
					"protocolVersion": PROTOCOL_VERSION,
					"capabilities": {},
					"clientInfo": {"name": "hub_erp", "version": __version__},
				},
			)
			session = opened.headers.get("Mcp-Session-Id")
			if not session:
				raise Ms365MailError("the mail server opened no session")

			self.http.headers["Mcp-Session-Id"] = session
			self._post("notifications/initialized", None, notification=True)
		except Ms365MailError:
			if "Mcp-Session-Id" in self.http.headers:
				self.__exit__()
			else:
				self.http.close()
			raise

		return self

	def __exit__(self, *_exc) -> None:
		try:
			self.http.delete(self.url)
		except Ms365MailError:
			pass

		self.http.close()

	def call[Answer: BaseModel](self, tool: str, arguments: dict, shape: type[Answer]) -> Answer:
		"""Runs one tool of the mail server on the mailbox and gives back its JSON answer as `shape`."""
		answered = self._post(
			"tools/call", {"name": tool, "arguments": {"userId": self.mailbox, **arguments}}
		)
		try:
			reply = McpReply.model_validate_json(_json_of(answered.text))
		except ValidationError as error:
			raise Ms365MailError(f"{tool}: the mail server's answer is not an MCP answer") from error

		if reply.error is not None:
			raise Ms365MailError(f"{tool}: {reply.error.message or f'JSON-RPC error {reply.error.code}'}")
		if reply.is_error:
			raise Ms365MailError(f"{tool}: {reply.text()}")

		try:
			return shape.model_validate_json(reply.text())
		except ValidationError as error:
			raise Ms365MailError(f"{tool}: the mail server's answer has an unknown shape") from error

	def _post(self, method: str, params: dict | None, notification: bool = False) -> requests.Response:
		message: dict = {"jsonrpc": "2.0", "method": method}
		if params is not None:
			message["params"] = params
		if not notification:
			self.next_id += 1
			message["id"] = self.next_id

		response = self.http.post(self.url, json=message)
		if response.status_code >= 400:
			raise Ms365MailError(f"the mail server answered HTTP {response.status_code}")
		return response


def _unreached(error: requests.RequestException) -> Ms365MailError:
	return Ms365MailError(f"the mail server could not be reached ({type(error).__name__})")


def _json_of(text: str) -> str:
	"""The JSON of an answer, which the server sends as plain JSON or as one server-sent event."""
	data = [line.removeprefix("data:").strip() for line in text.splitlines() if line.startswith("data:")]
	return data[-1] if data else text

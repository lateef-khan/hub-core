"""Hub Core's Microsoft 365 mail server (ms365-mail-image), the mailbox of Microsoft Outlook, as MCP tools.

`outlook_mail_tools` gives an agent the tools it names. `Mailbox` and the helpers under it are for a workflow step that
writes to the mailbox in code, with no agent. Both send the mail server's one key, MS365_MAIL_API_KEY, as `X-Api-Key`:
a shared service key, not an agent's. Read agno-image/README.md.
"""

import os
from contextlib import AsyncExitStack, suppress
from typing import Protocol

from agno.tools.mcp import MCPTools
from fastmcp import Client
from pydantic import BaseModel, ValidationError

from hub_agno.mcp_call import call_tool, mcp_client
from hub_agno.types.call_error import CallError
from hub_agno.types.folder import Folder
from hub_agno.types.folder_list import FolderList
from hub_agno.types.graph_item import GraphItem
from hub_agno.types.message_categories import MessageCategories

MAIL_MCP_URL = "http://ms365-mail:8000/mcp"
MAIL_URL_SETTING = "MAIL_MCP_URL"
MAIL_KEY_NAME = "MS365_MAIL_API_KEY"
MAIL_KEY_HEADER = "X-Api-Key"
MAIL_SECONDS = 60
ALREADY_EXISTS = "409"


def mail_url() -> str:
	"""Return MAIL_MCP_URL (AGNO_MAIL_MCP_URL in secrets/<env>.env); empty, the stack's mail server."""
	return os.environ.get(MAIL_URL_SETTING, "").strip() or MAIL_MCP_URL


def mail_key_header() -> dict[str, str]:
	"""Return the mail server's key as its header, read at each call so an import reads no key."""
	key = os.environ.get(MAIL_KEY_NAME, "").strip()

	if not key:
		raise CallError(
			f"{MAIL_KEY_NAME} is not set: the mail server's key (AGNO_{MAIL_KEY_NAME} in secrets/<env>.env)"
		)

	return {MAIL_KEY_HEADER: key}


def outlook_mail_tools(tools: list[str]) -> MCPTools:
	"""Return the mail server's MCP tools of these names, for an agent. The mail server offers only the tools the
	company lists in OPENWEBUI_MS365_MAIL_TOOLS. Each tool call opens its own session and closes it in the same task, so
	a run leaves no mail server process behind."""
	return MCPTools(
		name="outlook_mail",
		url=mail_url(),
		transport="streamable-http",
		include_tools=list(tools),
		header_provider=mail_key_header,
		refresh_connection=True,
	)


class Mail(Protocol):
	async def call[Answer: BaseModel](self, tool: str, arguments: dict, shape: type[Answer]) -> Answer: ...


class Mailbox:
	"""One mailbox through the mail server, for one workflow step. The session opens on the first call; `aclose` ends it.

	Each session is one mail server process, so a step keeps one for all its calls. The step closes it in its own task:
	the MCP client cannot close a session another task opened, and Agno does not promise one task for all of a run's
	steps.
	"""

	def __init__(self, address: str) -> None:
		self.address = address
		self.stack = AsyncExitStack()
		self.client: Client | None = None

	async def call[Answer: BaseModel](self, tool: str, arguments: dict, shape: type[Answer]) -> Answer:
		"""Run one tool of the mail server on the mailbox (`userId`) and return its JSON answer as `shape`."""
		if self.client is None:
			client = mcp_client(mail_url(), mail_key_header(), MAIL_SECONDS)

			try:
				self.client = await self.stack.enter_async_context(client)
			except Exception as error:
				raise CallError(f"the mail server could not be reached ({type(error).__name__})") from None

		text = await call_tool(self.client, tool, {"userId": self.address, **arguments})

		try:
			return shape.model_validate_json(text)
		except ValidationError:
			raise CallError(f"{tool}: the mail server's answer has an unknown shape") from None

	async def aclose(self) -> None:
		"""End the session. One that fails to close times out at the server."""
		with suppress(Exception):
			await self.stack.aclose()

		self.client = None


async def move_message(mail: Mail, message_id: str, folder_id: str) -> None:
	await mail.call(
		"move-shared-mailbox-message",
		{"messageId": message_id, "body": {"DestinationId": folder_id}},
		GraphItem,
	)


async def folder_id(mail: Mail, name: str) -> str:
	"""Return the id of the top-level folder of that name, made when it is missing.

	A folder made since the look, by a person or another run, makes Graph answer 409: then it looks again.
	"""
	found = await find_folder(mail, name)

	if found:
		return found

	try:
		return (await mail.call("create-shared-mailbox-folder", {"body": {"displayName": name}}, Folder)).id
	except CallError as error:
		if ALREADY_EXISTS not in str(error):
			raise

		found = await find_folder(mail, name)

		if not found:
			raise

		return found


async def find_folder(mail: Mail, name: str) -> str | None:
	"""Return the id of the top-level folder of that name, without regard to case, or None. OData doubles a quote."""
	quoted = name.replace("'", "''")
	listed = await mail.call(
		"list-shared-mailbox-folders", {"filter": f"displayName eq '{quoted}'"}, FolderList
	)

	return listed.value[0].id if listed.value else None


async def get_categories(mail: Mail, message_id: str) -> list[str]:
	answer = await mail.call(
		"get-shared-mailbox-message", {"messageId": message_id, "select": "categories"}, MessageCategories
	)

	return answer.categories


async def set_categories(mail: Mail, message_id: str, categories: list[str]) -> None:
	"""Microsoft replaces the whole list, so the caller passes every label the email keeps."""
	await mail.call(
		"update-shared-mailbox-message",
		{"messageId": message_id, "body": {"categories": categories}},
		GraphItem,
	)

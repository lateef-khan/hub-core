"""A fake of Hub Core's Outlook mail server (ms365-mail-image), in process, for the tests of hub_agno's Outlook mail tools.

Its tools have the names and arguments of the mail server, on a one-mailbox Microsoft: a move gives the message a new id,
a folder made twice is a 409, folders are matched by name without regard to case, a quote in a filter's text must be
doubled (OData), and a refused call is an MCP error result holding Microsoft Graph's error text. It keeps the X-Api-Key of each request and counts the MCP sessions.
"""

import json
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

NOT_FOUND = "Microsoft Graph API error: 404 Not Found - ErrorItemNotFound"
FOLDER_EXISTS = "Microsoft Graph API error: 409 Conflict - ErrorFolderExists"
BAD_FILTER = "Microsoft Graph API error: 400 Bad Request - BadRequest"


class FakeMailServer:
	def __init__(self, messages: dict[str, dict] | None = None) -> None:
		self.messages = messages or {}
		self.folders: dict[str, str] = {}
		self.made_meanwhile: set[str] = set()
		self.keys: list[str] = []
		self.mailboxes: list[str] = []
		self.sessions = 0
		self.moved = 0
		self.mcp = MCPServer("ms365-mail")

		for name, tool in {
			"list-shared-mailbox-folders": self.list_folders,
			"create-shared-mailbox-folder": self.create_folder,
			"get-shared-mailbox-message": self.get_message,
			"update-shared-mailbox-message": self.update_message,
			"move-shared-mailbox-message": self.move_message,
		}.items():
			self.mcp.tool(name=name)(tool)

		self.mcp_app = self.mcp.streamable_http_app(streamable_http_path="/mcp", host="127.0.0.1")

	def list_folders(self, userId: str, filter: str) -> str:
		self.mailboxes.append(userId)
		literal = filter.removeprefix("displayName eq '").removesuffix("'")

		if "'" in literal.replace("''", ""):
			raise ToolError(json.dumps({"error": BAD_FILTER}))

		wanted = literal.replace("''", "'")
		found = [
			{"id": id_, "displayName": name}
			for name, id_ in self.folders.items()
			if name.lower() == wanted.lower()
		]

		return json.dumps({"value": found})

	def create_folder(self, userId: str, body: dict) -> str:
		self.mailboxes.append(userId)
		name = body["displayName"]

		if name in self.made_meanwhile:
			self.folders[name] = f"folder-{len(self.folders) + 1}"

		if name.lower() in (existing.lower() for existing in self.folders):
			raise ToolError(json.dumps({"error": FOLDER_EXISTS}))

		self.folders[name] = f"folder-{len(self.folders) + 1}"

		return json.dumps({"id": self.folders[name], "displayName": name})

	def get_message(self, userId: str, messageId: str, select: str) -> str:
		message = self.message(userId, messageId)

		return json.dumps({"id": messageId, **{name: message[name] for name in select.split(",")}})

	def update_message(self, userId: str, messageId: str, body: dict) -> str:
		self.message(userId, messageId).update(body)

		return json.dumps({"id": messageId})

	def move_message(self, userId: str, messageId: str, body: dict) -> str:
		message = self.message(userId, messageId)
		del self.messages[messageId]
		self.moved += 1
		moved_id = f"MOVED-{self.moved}"
		self.messages[moved_id] = {**message, "folder": body["DestinationId"]}

		return json.dumps({"id": moved_id})

	def message(self, userId: str, messageId: str) -> dict:
		self.mailboxes.append(userId)

		if messageId not in self.messages:
			raise ToolError(json.dumps({"error": NOT_FOUND}))

		return self.messages[messageId]

	async def __call__(self, scope, receive, send) -> None:
		if scope["type"] != "http":
			await self.mcp_app(scope, receive, send)
			return

		self.keys.append(dict(scope["headers"]).get(b"x-api-key", b"").decode())
		messages = [await receive()]

		while messages[-1].get("more_body"):
			messages.append(await receive())

		if b'"initialize"' in b"".join(message.get("body", b"") for message in messages):
			self.sessions += 1

		async def replay():
			return messages.pop(0) if messages else await receive()

		await self.mcp_app(scope, replay, send)

	@contextmanager
	def serve(self) -> Iterator[str]:
		"""Serve the fake on a free port of 127.0.0.1 and give its MCP address."""
		with socket.socket() as probe:
			probe.bind(("127.0.0.1", 0))
			port = probe.getsockname()[1]

		server = uvicorn.Server(uvicorn.Config(self, host="127.0.0.1", port=port, log_level="warning"))
		thread = threading.Thread(target=server.run, daemon=True)
		thread.start()

		while not server.started:
			time.sleep(0.01)

		try:
			yield f"http://127.0.0.1:{port}/mcp"
		finally:
			server.should_exit = True
			thread.join()

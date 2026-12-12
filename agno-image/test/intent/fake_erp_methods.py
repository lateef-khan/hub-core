"""A fake of the ERP's MCP endpoint with its tool `call_method`, in process, for the router's ERP calls.

`call_method(method, args)` answers as the framework does, the method's return inside "message", from `answers`; a
method it does not know is an MCP error result, as a method that is not whitelisted. It keeps each call, and each
request's Authorization and X-Hub-Run-Note headers.
"""

import json
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError


class FakeErpMethods:
	def __init__(self, answers: dict[str, Any]) -> None:
		self.answers = answers
		self.calls: list[tuple[str, dict]] = []
		self.headers: list[tuple[str, str]] = []
		self.mcp = MCPServer("erp")
		self.mcp.tool(name="call_method")(self.call_method)
		self.mcp_app = self.mcp.streamable_http_app(streamable_http_path="/api/v2/mcp", host="127.0.0.1")

	def call_method(self, method: str, args: dict) -> str:
		self.calls.append((method, args))

		if method not in self.answers:
			raise ToolError(f"{method} is not whitelisted")

		return json.dumps({"message": self.answers[method]})

	async def __call__(self, scope, receive, send) -> None:
		if scope["type"] == "http":
			headers = dict(scope["headers"])
			self.headers.append(
				(headers.get(b"authorization", b"").decode(), headers.get(b"x-hub-run-note", b"").decode())
			)

		await self.mcp_app(scope, receive, send)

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
			yield f"http://127.0.0.1:{port}/api/v2/mcp"
		finally:
			server.should_exit = True
			thread.join()

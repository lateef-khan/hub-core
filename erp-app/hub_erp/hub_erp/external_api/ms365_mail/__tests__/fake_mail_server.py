# License: MIT
"""A fake of Hub Core's mail server's HTTP edge (`ms365-mail-image/`): MCP over Streamable HTTP, the key in
`X-Api-Key`, one session (`Mcp-Session-Id`) that a `DELETE` closes. Each tool answers the text a test sets in `answers`,
with `isError` when the test says so; a tool it has no answer for is a JSON-RPC error, as the server gives one."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "fake-mail-api-key"
SESSION = "session-1"


class FakeMailServer:
	def __init__(self, sse=False):
		# Tool name -> (the text of its result, whether it is an error).
		self.answers: dict[str, tuple[str, bool]] = {}
		# The JSON-RPC method of each request that got past the key.
		self.methods: list[str] = []
		# The arguments of each tool call, `userId` included.
		self.calls: list[tuple[str, dict]] = []
		self.sessions_open: set[str] = set()
		# JSON-RPC methods the server answers with HTTP 500.
		self.failing: set[str] = set()
		outer = self

		class Handler(BaseHTTPRequestHandler):
			def do_DELETE(self):
				outer.sessions_open.discard(self.headers.get("Mcp-Session-Id"))
				self.reply(200, None)

			def do_POST(self):
				body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
				if self.headers.get("X-Api-Key") != KEY:
					return self.reply(401, {"error": "unauthorized"})

				outer.methods.append(body["method"])
				if body["method"] in outer.failing:
					return self.reply(500, {"error": "internal"})
				if body["method"] == "initialize":
					outer.sessions_open.add(SESSION)
					result = {"jsonrpc": "2.0", "id": body["id"], "result": {"protocolVersion": "2025-03-26"}}
					return self.reply(200, result, {"Mcp-Session-Id": SESSION})
				if self.headers.get("Mcp-Session-Id") != SESSION:
					return self.reply(400, {"error": "no session"})
				if "id" not in body:
					return self.reply(202, None)

				name, arguments = body["params"]["name"], body["params"]["arguments"]
				outer.calls.append((name, arguments))
				if name not in outer.answers:
					error = {"code": -32602, "message": f"Tool {name} not found"}
					return self.reply(200, {"jsonrpc": "2.0", "id": body["id"], "error": error})

				text, is_error = outer.answers[name]
				result = {"content": [{"type": "text", "text": text}], "isError": is_error}
				self.reply(200, {"jsonrpc": "2.0", "id": body["id"], "result": result})

			def reply(self, status, payload, headers=None):
				if payload is None:
					data, kind = b"", "application/json"
				elif sse:
					data = f"event: message\ndata: {json.dumps(payload)}\n\n".encode()
					kind = "text/event-stream"
				else:
					data, kind = json.dumps(payload).encode(), "application/json"

				self.send_response(status)
				self.send_header("Content-Type", kind)
				self.send_header("Content-Length", str(len(data)))
				for name, value in (headers or {}).items():
					self.send_header(name, value)
				self.end_headers()
				self.wfile.write(data)

			def log_message(self, *args):
				pass

		self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.url = f"http://127.0.0.1:{self.server.server_port}/mcp"
		threading.Thread(target=self.server.serve_forever, daemon=True).start()

	def close(self):
		self.server.shutdown()
		self.server.server_close()

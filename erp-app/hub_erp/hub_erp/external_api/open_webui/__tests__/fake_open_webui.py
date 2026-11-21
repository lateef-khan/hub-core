# License: MIT
"""A fake of Open WebUI v0.13.3 that serves the five calls the agent client makes, as a lab against the real image
proved them: the model record, a new chat, the streamed completion (which returns once the answer is saved in the
chat), the saved chat, and the delete."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "fake-token"
MODEL = "helper"
TOOL_IDS = ["server:mcp:dab-helper", "server:mcp:erp-helper"]
ANSWER = "It shipped on Monday."


class FakeOpenWebUi:
	def __init__(self):
		self.requests: list[tuple[str, str]] = []
		self.completions: list[dict] = []
		self.chats: dict[str, dict] = {}
		# What the model's answer saves into the reply: a test may change it.
		self.saved = {
			"content": ANSWER,
			"output": [
				{"type": "reasoning", "content": [{"type": "output_text", "text": "thinking"}]},
				{"type": "function_call", "name": "order_status", "arguments": "{}"},
				{"type": "function_call_output", "output": [{"type": "input_text", "text": "{}"}]},
				{"type": "message", "content": [{"type": "output_text", "text": ANSWER}]},
			],
		}
		self.answer_delay = 0.0
		# Seconds the streamed answer waits before each chunk it sends, then it ends.
		self.stream_gaps: list[float] = []
		outer = self

		class Handler(BaseHTTPRequestHandler):
			def do_GET(self):
				self.handle_call("GET")

			def do_POST(self):
				self.handle_call("POST")

			def do_DELETE(self):
				self.handle_call("DELETE")

			def handle_call(self, method):
				path = self.path
				outer.requests.append((method, path.split("?")[0]))
				if self.headers.get("Authorization") != f"Bearer {TOKEN}":
					return self.reply(401, {"detail": "Not authenticated"})

				length = int(self.headers.get("Content-Length") or 0)
				body = json.loads(self.rfile.read(length)) if length else None
				chat_id = path.rsplit("/", 1)[1]

				if method == "GET" and path == f"/api/v1/models/model?id={MODEL}":
					return self.reply(200, {"id": MODEL, "meta": {"toolIds": TOOL_IDS}})
				if method == "POST" and path == "/api/v1/chats/new":
					new_id = f"chat-{len(outer.chats) + 1}"
					outer.chats[new_id] = body["chat"]
					return self.reply(200, {"id": new_id, "chat": body["chat"]})
				if method == "POST" and path == "/api/chat/completions":
					return self.complete(body)
				if method == "GET" and path.startswith("/api/v1/chats/"):
					return self.reply(200, {"id": chat_id, "chat": outer.chats[chat_id]})
				if method == "DELETE" and path.startswith("/api/v1/chats/"):
					outer.chats.pop(chat_id, None)
					return self.reply(200, True)
				return self.reply(404, {"detail": "Not Found"})

			def complete(self, body):
				outer.completions.append(body)
				time.sleep(outer.answer_delay)
				if outer.stream_gaps:
					return self.stream(outer.stream_gaps)

				# A chat the client deleted after a timeout is gone; Open WebUI's late answer then saves nowhere.
				if chat := outer.chats.get(body["chat_id"]):
					chat["history"]["messages"][body["id"]].update(outer.saved, done=True)
				return self.reply(200, None)

			def reply(self, status, payload):
				data = json.dumps(payload).encode()
				self.send_response(status)
				self.send_header("Content-Type", "application/json")
				self.send_header("Content-Length", str(len(data)))
				self.end_headers()
				self.wfile.write(data)

			def stream(self, gaps):
				self.protocol_version = "HTTP/1.1"
				self.close_connection = True
				self.send_response(200)
				self.send_header("Content-Type", "text/event-stream")
				self.send_header("Transfer-Encoding", "chunked")
				self.end_headers()
				try:
					for gap in gaps:
						time.sleep(gap)
						event = b"data: {}\n\n"
						self.wfile.write(b"%x\r\n%s\r\n" % (len(event), event))
						self.wfile.flush()
					self.wfile.write(b"0\r\n\r\n")
				except OSError:
					pass

			def log_message(self, *args):
				pass

		self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.url = f"http://127.0.0.1:{self.server.server_port}"
		threading.Thread(target=self.server.serve_forever, daemon=True).start()

	def close(self):
		self.server.shutdown()
		self.server.server_close()

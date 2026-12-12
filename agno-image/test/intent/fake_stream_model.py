"""A fake OpenAI-compatible model that streams, for the company agent's tests, with no network.

Each model call gets the next of `responses`: a list of text pieces, and maybe a last tool call `(name, arguments)`.
It streams them as Chat Completions chunks, as a real server does, and keeps each request's body.
"""

import http.server
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from agno.models.openai.like import OpenAILike

Response = list[str | tuple[str, dict[str, Any]]]


def chunk(delta: dict[str, Any], finish: str | None = None) -> bytes:
	body = {
		"id": "fake",
		"object": "chat.completion.chunk",
		"created": 0,
		"model": "fake",
		"choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
	}

	return f"data: {json.dumps(body)}\n\n".encode()


def stream(response: Response, call: int) -> bytes:
	pieces = [chunk({"role": "assistant", "content": ""})]
	finish = "stop"

	for piece in response:
		if isinstance(piece, str):
			pieces.append(chunk({"content": piece}))
			continue

		name, arguments = piece
		tool_call = {"index": 0, "id": f"call-{call}", "type": "function"}
		tool_call["function"] = {"name": name, "arguments": json.dumps(arguments)}
		pieces.append(chunk({"tool_calls": [tool_call]}))
		finish = "tool_calls"

	return b"".join([*pieces, chunk({}, finish), b"data: [DONE]\n\n"])


@contextmanager
def fake_stream_model(*responses: Response) -> Iterator[tuple[OpenAILike, list[dict]]]:
	"""Yield the model and the list of the requests it gets."""
	left = list(responses)
	requests: list[dict] = []

	class Model(http.server.BaseHTTPRequestHandler):
		def do_POST(self) -> None:
			requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
			body = stream(left.pop(0), len(requests))

			self.send_response(200)
			self.send_header("Content-Type", "text/event-stream")
			self.send_header("Content-Length", str(len(body)))
			self.end_headers()
			self.wfile.write(body)

		def log_message(self, format: str, *args: object) -> None:
			"""Print no line for each call, so a test's output shows only the test."""

	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
	thread = threading.Thread(target=server.serve_forever, daemon=True)
	thread.start()

	try:
		yield (
			OpenAILike(base_url=f"http://127.0.0.1:{server.server_port}/v1", api_key="fake", id="fake"),
			requests,
		)
	finally:
		server.shutdown()
		server.server_close()
		thread.join()

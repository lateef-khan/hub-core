"""A fake of the company's model for an agent's tests, with no network: an OpenAI-compatible server on 127.0.0.1. The
test that `just agents new` writes runs its agent or workflow on it."""

import http.server
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager

from agno.models.openai.like import OpenAILike


@contextmanager
def fake_model(*answers: str) -> Iterator[OpenAILike]:
	"""Yield a model that answers each call with the next of these answers, and the last one again after them. It
	answers a run that does not stream."""
	if not answers:
		raise ValueError("fake_model needs at least one answer.")

	left = list(answers)

	class Model(http.server.BaseHTTPRequestHandler):
		def do_POST(self) -> None:
			request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
			answer = left.pop(0) if len(left) > 1 else left[0]
			body = json.dumps(
				{
					"id": "fake",
					"object": "chat.completion",
					"created": 0,
					"model": request["model"],
					"choices": [
						{
							"index": 0,
							"message": {"role": "assistant", "content": answer},
							"finish_reason": "stop",
						}
					],
					"usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
				}
			).encode()

			self.send_response(200)
			self.send_header("Content-Type", "application/json")
			self.send_header("Content-Length", str(len(body)))
			self.end_headers()
			self.wfile.write(body)

		def log_message(self, format: str, *args: object) -> None:
			"""Print no line for each call, so a test's output shows only the test."""

	server = http.server.HTTPServer(("127.0.0.1", 0), Model)
	thread = threading.Thread(target=server.serve_forever, daemon=True)
	thread.start()

	try:
		yield OpenAILike(base_url=f"http://127.0.0.1:{server.server_port}/v1", api_key="fake", id="fake")
	finally:
		server.shutdown()
		server.server_close()
		thread.join()

"""A fake OpenAI-compatible model for test/test.sh, at http://fake-model:8000/v1.

Its first answer calls the ERP tool get_document; once the tool's answer is in the chat, it answers with it. It
prints the names of the tools each request offers, so the test sees that erp_tools offers only the named ones.
"""

import http.server
import json


def answer(request: dict) -> dict:
	tool_answers = [message["content"] for message in request["messages"] if message["role"] == "tool"]

	if tool_answers:
		message = {"role": "assistant", "content": f"The ERP says: {tool_answers[-1]}"}
		finish = "stop"
	else:
		call = {"name": "get_document", "arguments": json.dumps({"name": "CUST-1"})}
		message = {
			"role": "assistant",
			"content": None,
			"tool_calls": [{"id": "call-1", "type": "function", "function": call}],
		}
		finish = "tool_calls"

	return {
		"id": "fake",
		"object": "chat.completion",
		"created": 0,
		"model": request["model"],
		"choices": [{"index": 0, "message": message, "finish_reason": finish}],
		"usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
	}


class Model(http.server.BaseHTTPRequestHandler):
	def do_POST(self) -> None:
		request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
		print("Tools:", " ".join(tool["function"]["name"] for tool in request.get("tools", [])), flush=True)
		body = json.dumps(answer(request)).encode()
		self.send_response(200)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)


http.server.HTTPServer(("0.0.0.0", 8000), Model).serve_forever()

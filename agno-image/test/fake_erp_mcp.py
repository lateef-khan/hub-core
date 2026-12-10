"""A fake of the ERP for test/test.sh, at http://fake-erp:8080: its MCP endpoint at /api/v2/mcp with two tools, and
AI Settings' model servers for Agno.

It prints the Authorization header of each MCP request, so the test sees which key the agent sent, and the run note of
each tool call, so the test sees that a call in an Ask AI run carries the run's note. It gives the model servers only
to a read that Agno's key signed (the seed in AGNO_SEED): first a server that is down, then the fake model.
"""

import base64
import json
import os

import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from mcp.server.mcpserver import MCPServer

MODEL_SERVERS = "/api/method/hub_erp.ai_settings.model_servers.model_servers"
AGNO_KEY = Ed25519PrivateKey.from_private_bytes(base64.b64decode(os.environ["AGNO_SEED"])).public_key()
SERVERS = {
	"servers": [
		{"address": "http://fake-model-down:8000/v1", "key": "down-key", "model": "fake"},
		{"address": "http://fake-model:8000/v1", "key": "model-key", "model": "fake"},
	],
	"efforts": {},
}

server = MCPServer("erp")


@server.tool()
def get_document(name: str) -> str:
	return f"{name} is the customer Acme Test."


@server.tool()
def delete_document(name: str) -> str:
	return f"{name} is deleted."


mcp_app = server.streamable_http_app(streamable_http_path="/api/v2/mcp", host="0.0.0.0")


async def app(scope, receive, send) -> None:
	if scope["type"] != "http":
		await mcp_app(scope, receive, send)
		return

	headers = dict(scope["headers"])

	if scope["path"] == MODEL_SERVERS:
		await model_servers(headers.get(b"x-hub-agno-note", b"").decode(), send)
		return

	print("Authorization:", headers.get(b"authorization", b"").decode(), flush=True)
	messages = [await receive()]

	while messages[-1].get("more_body"):
		messages.append(await receive())

	if b'"tools/call"' in b"".join(message.get("body", b"") for message in messages):
		print("Tool call run note:", headers.get(b"x-hub-run-note", b"").decode(), flush=True)

	async def replay():
		return messages.pop(0) if messages else await receive()

	await mcp_app(scope, replay, send)


async def model_servers(note: str, send) -> None:
	try:
		jwt.decode(
			note, AGNO_KEY, algorithms=["EdDSA"], audience="hub-erp", options={"require": ["exp", "sub"]}
		)
		status, body = 200, {"message": SERVERS}
		print("Model servers: read with Agno's note", flush=True)
	except jwt.InvalidTokenError:
		status, body = 401, {"exc_type": "AuthenticationError"}
		print("Model servers: refused", flush=True)

	await send(
		{"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json")]}
	)
	await send({"type": "http.response.body", "body": json.dumps(body).encode()})


uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")

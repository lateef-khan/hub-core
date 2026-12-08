"""A fake of the ERP's MCP endpoint for test/test.sh, at http://fake-erp:8080/api/v2/mcp, with two tools.

It prints the Authorization header of each request, so the test sees which key the agent sent, and the run note of
each tool call, so the test sees that a call in an Ask AI run carries the run's note.
"""

import uvicorn
from mcp.server.mcpserver import MCPServer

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
	print("Authorization:", headers.get(b"authorization", b"").decode(), flush=True)
	# Read the whole body to see which call it is, then hand it to the MCP app as it came.
	messages = [await receive()]

	while messages[-1].get("more_body"):
		messages.append(await receive())

	if b'"tools/call"' in b"".join(message.get("body", b"") for message in messages):
		print("Tool call run note:", headers.get(b"x-hub-run-note", b"").decode(), flush=True)

	async def replay():
		return messages.pop(0) if messages else await receive()

	await mcp_app(scope, replay, send)


uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")

"""A fake of the ERP's MCP endpoint for test/test.sh, at http://fake-erp:8080/api/v2/mcp, with two tools.

It prints the Authorization header of each request, so the test sees which key the agent sent.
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
	if scope["type"] == "http":
		headers = dict(scope["headers"])
		print("Authorization:", headers.get(b"authorization", b"").decode(), flush=True)

	await mcp_app(scope, receive, send)


uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")

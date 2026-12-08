"""Call an MCP server's tool from code, outside any agent: a workflow step's one call, or its session of several.

The fastmcp client speaks the legacy protocol, as Agno's own MCP tools do.
"""

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from hub_agno.types.call_error import CallError


def mcp_client(url: str, headers: dict[str, str], seconds: float) -> Client:
	"""Return a client of the MCP server at url that sends these headers. `async with` opens its session."""
	return Client(StreamableHttpTransport(url, headers=headers), timeout=seconds, mode="legacy")


async def call_tool(client: Client, tool: str, arguments: dict) -> str:
	"""Run one tool and return its text. A refused call (the transport, a JSON-RPC error or a result with `isError`)
	raises CallError with the tool's name."""
	try:
		result = await client.call_tool(tool, arguments, raise_on_error=False)
	except Exception as error:  # noqa: BLE001 - see the docstring
		raise CallError(
			f"{tool}: the server could not be reached or refused the call ({type(error).__name__})"
		) from None

	text = "".join(getattr(part, "text", "") or "" for part in result.content)

	if result.is_error:
		raise CallError(f"{tool}: {text}")

	return text

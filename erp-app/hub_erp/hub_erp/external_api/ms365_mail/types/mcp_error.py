# License: MIT

from pydantic import BaseModel

from hub_erp.external_api.types.text import Text


class McpError(BaseModel):
	"""The JSON-RPC `error` of an MCP answer: the call itself was wrong (no such tool, bad arguments). Unknown fields
	are ignored."""

	code: int | None = None
	message: Text = ""

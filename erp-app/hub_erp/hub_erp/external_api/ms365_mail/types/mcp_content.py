# License: MIT

from pydantic import BaseModel

from hub_erp.external_api.types.text import Text


class McpContent(BaseModel):
	"""One item of an MCP tool's result. Hub Core's mail server answers one `text` item that holds JSON. The MCP server
	owns the shape, so unknown fields are ignored."""

	type: Text = ""
	text: Text = ""

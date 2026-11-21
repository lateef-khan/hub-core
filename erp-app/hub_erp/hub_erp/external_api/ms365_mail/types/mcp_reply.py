# License: MIT

from pydantic import AliasPath, BaseModel, Field

from hub_erp.external_api.ms365_mail.types.mcp_content import McpContent
from hub_erp.external_api.ms365_mail.types.mcp_error import McpError


class McpReply(BaseModel):
	"""A JSON-RPC answer to `tools/call` from Hub Core's mail server. `isError` true means the server or Microsoft said
	no (Graph's status is in the text); `error` means the call itself was wrong. Unknown fields are ignored."""

	content: list[McpContent] = Field(default_factory=list, validation_alias=AliasPath("result", "content"))
	is_error: bool = Field(False, validation_alias=AliasPath("result", "isError"))
	error: McpError | None = None

	def text(self) -> str:
		return self.content[0].text if self.content else ""

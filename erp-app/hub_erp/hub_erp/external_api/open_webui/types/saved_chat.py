# License: MIT

from pydantic import AliasPath, BaseModel, Field

from hub_erp.external_api.open_webui.types.saved_reply import SavedReply


class SavedChat(BaseModel):
	"""Open WebUI's answer to `GET /api/v1/chats/<id>`: the chat's messages by id. Unknown fields are ignored."""

	messages: dict[str, SavedReply] = Field(validation_alias=AliasPath("chat", "history", "messages"))

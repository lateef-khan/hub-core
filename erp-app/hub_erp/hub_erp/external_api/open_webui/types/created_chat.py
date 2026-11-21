# License: MIT

from pydantic import BaseModel, Field


class CreatedChat(BaseModel):
	"""Open WebUI's answer to `POST /api/v1/chats/new`. Unknown fields are ignored."""

	id: str = Field(min_length=1)

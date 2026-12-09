# License: MIT

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatMessage(BaseModel):
	"""A question or an answer of an old Ask AI chat, as Agno keeps it, in the shape of an AG-UI text message. Agno
	owns the shape, so its other fields are dropped."""

	model_config = ConfigDict(extra="ignore")

	id: str
	role: Literal["user", "assistant"]
	content: str = Field(min_length=1)

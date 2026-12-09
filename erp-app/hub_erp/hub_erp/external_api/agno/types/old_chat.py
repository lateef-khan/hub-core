# License: MIT

from datetime import datetime

from pydantic import BaseModel


class OldChat(BaseModel):
	"""One of a person's Ask AI chats with an agent: its thread, Agno's name for it (its first question) and when it
	was last used."""

	id: str
	title: str
	updated: datetime | None

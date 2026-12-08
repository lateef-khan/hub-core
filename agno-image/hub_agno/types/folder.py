from pydantic import BaseModel, Field


class Folder(BaseModel):
	"""A mail folder, as the mail server lists or makes it. Microsoft owns the shape, so unknown fields are ignored."""

	id: str = Field(min_length=1)

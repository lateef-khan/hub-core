from pydantic import BaseModel, Field


class MessageCategories(BaseModel):
	"""An email's labels (Outlook categories), as `get-shared-mailbox-message` gives them with `select=categories`.
	Microsoft owns the shape, so the other fields are ignored."""

	categories: list[str] = Field(default_factory=list)

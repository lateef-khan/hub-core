from pydantic import BaseModel


class GraphItem(BaseModel):
	"""What a write to the mailbox (a label change, a reply draft, a move) answers: the item's id. Microsoft owns the
	shape, so the other fields are ignored."""

	id: str

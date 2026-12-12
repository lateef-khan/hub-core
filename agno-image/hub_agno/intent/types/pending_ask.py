from pydantic import BaseModel, ConfigDict


class PendingAsk(BaseModel):
	"""A slot the router asked for, kept in the session until the next sentence: the intent, its slots so far, and
	every slot asked for in this question."""

	model_config = ConfigDict(extra="forbid")

	label: str
	score: float
	slots: dict[str, str]
	asked: list[str]

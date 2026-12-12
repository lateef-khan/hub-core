from pydantic import BaseModel


class IntentScore(BaseModel):
	"""The answer of `POST /workflows/<name>/intent`: the intent the words score best, its score, the slot values
	found in the words, and whether a lookup for the run started."""

	intent: str
	score: float
	slots: dict[str, str]
	prefetching: bool

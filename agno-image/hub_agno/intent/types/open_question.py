from typing import Literal

from pydantic import BaseModel, ConfigDict


class OpenQuestion(BaseModel):
	"""A yes or no question the router asked, kept in the session until the next sentence.

	`did_you_mean` asks whether `label` is what the caller meant; `instead` is the intent that won when another
	intent's signal asked it. `transfer` asks whether to transfer to a closed `department`; `move` is a transfer that
	is ready (the agent's, or an unclear call's), else a yes answers `label` again. `tries` counts unclear answers.
	"""

	model_config = ConfigDict(extra="forbid")

	kind: Literal["did_you_mean", "transfer"]
	label: str
	score: float
	text: str
	slots: dict[str, str] = {}
	ranked: list[tuple[str, float]] = []
	instead: str | None = None
	instead_score: float = 0.0
	department: str | None = None
	move: dict[str, str] | None = None
	tries: int = 0

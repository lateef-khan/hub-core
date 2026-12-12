from dataclasses import dataclass, field


@dataclass(frozen=True)
class Score:
	"""The model's best label for one sentence, its score, and every label with its score, best first."""

	label: str
	score: float
	ranked: tuple[tuple[str, float], ...] = field(default=(), compare=False)

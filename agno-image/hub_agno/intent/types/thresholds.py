from dataclasses import dataclass

ASK_GAP = 0.05


@dataclass(frozen=True)
class Thresholds:
	"""One intent's scores: from prefetch_at its lookup starts early, from answer_at its template answers."""

	prefetch_at: float
	answer_at: float

	def ask_from(self) -> float:
		"""Return where 'did you mean' starts: no higher than prefetch_at, and below answer_at."""
		return min(self.prefetch_at, round(self.answer_at - ASK_GAP, 2))

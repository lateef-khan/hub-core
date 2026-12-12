"""Each intent's thresholds, picked from how the model scored sentences it was not trained on.

A template answer must be right, so answer_at needs ANSWER_PRECISION. A wrong early lookup only wastes the lookup, so
prefetch_at needs PREFETCH_PRECISION. A score with fewer than MIN_ANSWERS sentences at or above it is no evidence.
"""

from collections import defaultdict
from collections.abc import Iterable

from hub_agno.intent.types.thresholds import Thresholds

GRID = tuple(round(0.5 + step * 0.05, 2) for step in range(10))
ANSWER_PRECISION = 0.9
PREFETCH_PRECISION = 0.6
MIN_ANSWERS = 5
NEVER = 0.99


def lowest(scored: list[tuple[float, bool]], precision: float) -> float | None:
	"""Return the lowest grid score whose answers at or above it are right often enough, or None."""
	for floor in GRID:
		kept = [right for score, right in scored if score >= floor]

		if len(kept) >= MIN_ANSWERS and sum(kept) / len(kept) >= precision:
			return floor

	return None


def thresholds(results: Iterable[tuple[str, str, float]]) -> dict[str, Thresholds]:
	"""Return the thresholds of each label the model gave, from (true label, model's label, score) rows. An intent
	that is never right enough to answer gets NEVER, so its turns go to the agent."""
	by_label: dict[str, list[tuple[float, bool]]] = defaultdict(list)

	for true, label, score in results:
		by_label[label].append((score, true == label))

	found = {}

	for label, scored in by_label.items():
		answer_at = lowest(scored, ANSWER_PRECISION) or NEVER
		prefetch_at = min(lowest(scored, PREFETCH_PRECISION) or answer_at, answer_at)
		found[label] = Thresholds(prefetch_at, answer_at)

	return found

# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class DefaultComponents:
	"""The Warranty Components that are the default of their kind: the ones a coverage's parts and labor answers are
	about. None: no component of that kind is the default."""

	parts: str | None
	labor: str | None

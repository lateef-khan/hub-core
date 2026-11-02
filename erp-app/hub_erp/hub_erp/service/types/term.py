# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Term:
	"""What an Item's warranty gives one component, for the use the coverage is made for (`rule.terms_of`)."""

	# None: the whole unit, for an Item with no Warranty Terms (it gives ERPNext's `warranty_period`).
	component: str | None
	# Days from the start date. None with `lifetime`.
	days: int | None
	lifetime: bool = False

# License: MIT

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class HistoryEvent:
	"""One line of a unit's service history (`history.events_for`)."""

	# When it happened. A source that knows only the day gives a date.
	when: date | datetime
	# What happened, in words for the user: "Delivered", "Installed", "Warranty Claim".
	kind: str
	# The document behind the line. Empty for a line with no document.
	doctype: str | None = None
	name: str | None = None
	status: str | None = None
	detail: str | None = None

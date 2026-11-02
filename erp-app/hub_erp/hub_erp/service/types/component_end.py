# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ComponentEnd:
	"""Until when one coverage covers one component of the unit: a row of its Components table."""

	# None: the whole unit.
	component: str | None
	# The last covered day. None with `lifetime`.
	end_date: date | None
	lifetime: bool = False

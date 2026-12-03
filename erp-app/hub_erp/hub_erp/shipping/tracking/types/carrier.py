# License: MIT

import re
from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True)
class Carrier:
	"""A carrier Hub Core knows by name (carriers.py): its key, its name, the texts that name it (a Transporter's name,
	a label program's carrier), its public tracking page and the shapes of its numbers."""

	key: str
	name: str
	# Lowercase texts that name the carrier, matched as whole words in a Transporter's name.
	names: tuple[str, ...]
	# The public page, with `{number}` where the tracking number goes.
	link_format: str
	# Full-match patterns of its tracking numbers, for a number with no other clue.
	patterns: tuple[re.Pattern, ...] = ()

	def link(self, number: str) -> str:
		return self.link_format.format(number=quote(number, safe=""))

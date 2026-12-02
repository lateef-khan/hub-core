# License: MIT

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Comparison:
	"""What changed from one BOM to another, by BOM Item row."""

	# The rows (their BOM Item names) that only the newer BOM has.
	added: frozenset[str] = frozenset()
	# The rows (their BOM Item names) that only the older BOM has.
	removed: frozenset[str] = frozenset()
	# A row of the newer BOM whose fields changed: the value each changed field had in the older BOM, by column
	# name. Every field the ERP reports, such as Amount, not only the ones the grid has a column for.
	changed: dict[str, dict[str, Any]] = field(default_factory=dict)
	# The fields of the BOM itself that differ: `(fieldname, older, newer)`.
	header: list[tuple[str, Any, Any]] = field(default_factory=list)

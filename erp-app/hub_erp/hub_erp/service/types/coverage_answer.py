# License: MIT

from dataclasses import dataclass
from datetime import date

from hub_erp.service.types.component_answer import ComponentAnswer


@dataclass(frozen=True)
class CoverageAnswer:
	"""What the coverage of one unit says on one day (`coverage.resolve`)."""

	# The latest end dates of the default Parts and Labor components of the coverage that has started. None: none has one.
	parts_covered_until: date | None
	labor_covered_until: date | None
	parts_covered: bool
	labor_covered: bool
	# The Warranty Coverages that still cover the unit on that day, by name.
	coverages: tuple[str, ...]
	# The default Parts or Labor component is covered for life.
	parts_lifetime: bool = False
	labor_lifetime: bool = False
	# Every other component the coverage names (a frame, a motor), in the order the coverage lists them.
	components: tuple[ComponentAnswer, ...] = ()
	# Every component the coverage names: the default Parts and Labor first, then the others in the order listed.
	named: tuple[ComponentAnswer, ...] = ()

	@property
	def any_covered(self) -> bool:
		return self.parts_covered or self.labor_covered or any(part.covered for part in self.components)

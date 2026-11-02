# License: MIT

from dataclasses import dataclass

from hub_erp.service.types.component_answer import ComponentAnswer


@dataclass(frozen=True)
class CoverageAnswer:
	"""What the coverage of one unit says on one day (`coverage.resolve`)."""

	# The Warranty Coverages that still cover the unit on that day, by name.
	coverages: tuple[str, ...]
	# Every component the coverage that has started names, in the order the coverages list them.
	components: tuple[ComponentAnswer, ...] = ()

	@property
	def any_covered(self) -> bool:
		return any(part.covered for part in self.components)

# License: MIT

from dataclasses import dataclass

from hub_erp.service.types.component_answer import ComponentAnswer


@dataclass(frozen=True)
class CoverageView:
	"""What the coverage screens show (`rule.view_of`): a short status, and a table row for each component."""

	# "covered" (every component), "partly" or "none".
	status: str
	covered: int
	total: int
	# The covered components first, then the ended ones.
	rows: tuple[ComponentAnswer, ...]

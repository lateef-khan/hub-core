# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class BomVersion:
	"""One BOM as the BOM picker shows it: which version of its item, when it was made, and its state."""

	name: str
	item: str
	item_name: str
	# "001", "001 (amended 1)", or blank when the BOM does not carry the ERP's own name.
	version: str
	# The date the ERP made the BOM (its `creation`), as YYYY-MM-DD.
	created: str
	# Draft, Default, Active, Inactive or Cancelled.
	state: str

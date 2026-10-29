# License: MIT
"""Makes the dealer fields and the starting dealer group on every install and migrate, with the other service fields
(`service/apply.py`)."""

from hub_erp.service.dealers.custom_fields import apply_dealer_fields
from hub_erp.service.dealers.seeds import seed_dealer_group


def apply_dealers() -> list[str]:
	"""Returns the settings the starting setup wrote; a second run writes none."""
	apply_dealer_fields()
	return seed_dealer_group()

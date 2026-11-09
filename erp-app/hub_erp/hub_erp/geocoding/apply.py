# License: MIT
"""Makes the fields of geocoding on every install and migrate of hub_erp (`hooks.py`)."""

from hub_erp.geocoding.custom_fields import apply_custom_fields


def apply_geocoding() -> list[str]:
	"""The `after_install` and `after_migrate` hook for geocoding."""
	apply_custom_fields()

	return ["geocoding fields"]

# License: MIT
"""Makes the fields of geolocation on every install and migrate of hub_erp (`hooks.py`)."""

from hub_erp.geolocation.custom_fields import apply_custom_fields


def apply_geolocation() -> list[str]:
	"""The `after_install` and `after_migrate` hook for geolocation."""
	apply_custom_fields()

	return ["geolocation fields"]

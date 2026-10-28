# License: MIT
"""Makes the contractor fields, the starting setup and the offer Notification on every install and migrate, with the
other service fields (`service/apply.py`)."""

from hub_erp.service.contractors.custom_fields import apply_contractor_fields
from hub_erp.service.contractors.offer_notification import apply_offer_notification
from hub_erp.service.contractors.seeds import seed_contractor_setup


def apply_contractors() -> list[str]:
	"""Returns the settings the starting setup wrote, and the offer Notification when it made it; a second run writes
	none."""
	apply_contractor_fields()
	return seed_contractor_setup() + apply_offer_notification()

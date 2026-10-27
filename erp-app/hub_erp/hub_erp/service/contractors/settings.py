# License: MIT
"""The "Contractors" section of Support Settings: who the contractors are, the two Items their prices are kept on, the
hours a cost estimate counts, and the Email Template a booked contractor gets.

Each is the company's to change. The group and the two Items are made once, the first time (`seeds.py`).
"""

import frappe
from frappe.utils import flt

SUPPORT_SETTINGS = "Support Settings"

GROUP = "contractor_group"
VISIT_FEE_ITEM = "contractor_visit_fee_item"
LABOR_HOUR_ITEM = "contractor_labor_hour_item"
ESTIMATE_HOURS = "contractor_estimate_hours"
JOB_EMAIL_TEMPLATE = "contractor_job_email_template"

# The hours of a visit that a cost estimate counts until the company sets its own.
DEFAULT_ESTIMATE_HOURS = 1.0


def _value(field: str) -> str:
	return frappe.db.get_single_value(SUPPORT_SETTINGS, field) or ""


def contractor_group() -> str:
	"""The Supplier Group of the contractors. A contractor is a Supplier in it, or in a group under it."""
	return _value(GROUP)


def visit_fee_item() -> str:
	return _value(VISIT_FEE_ITEM)


def labor_hour_item() -> str:
	return _value(LABOR_HOUR_ITEM)


def estimate_hours() -> float:
	hours = flt(frappe.db.get_single_value(SUPPORT_SETTINGS, ESTIMATE_HOURS))
	return hours if hours > 0 else DEFAULT_ESTIMATE_HOURS


def job_email_template() -> str:
	return _value(JOB_EMAIL_TEMPLATE)

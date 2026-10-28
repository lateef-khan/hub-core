# License: MIT
"""The "Contractors" section of Support Settings: who the contractors are, the two Items their prices are kept on, the
hours a cost estimate counts, the Email Template a booked contractor gets, and how much a visit needs its model's skills.

Each is the company's to change. The group and the two Items are made once, the first time (`seeds.py`).
"""

import frappe
from frappe.utils import flt

from hub_erp.service.contractors.skills import IMPORTANCES, NICE

SUPPORT_SETTINGS = "Support Settings"

GROUP = "contractor_group"
VISIT_FEE_ITEM = "contractor_visit_fee_item"
LABOR_HOUR_ITEM = "contractor_labor_hour_item"
ESTIMATE_HOURS = "contractor_estimate_hours"
JOB_EMAIL_TEMPLATE = "contractor_job_email_template"
MODEL_SKILL_IMPORTANCE = "contractor_model_skill_importance"

# The hours of a visit that a cost estimate counts until the company sets its own.
DEFAULT_ESTIMATE_HOURS = 1.0
# A visit's model skill only lifts a contractor until the company says a visit must have it.
DEFAULT_MODEL_SKILL_IMPORTANCE = NICE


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


def model_skill_importance() -> str:
	"""How much a visit needs the skills of its model: a must-have or a nice-to-have."""
	importance = _value(MODEL_SKILL_IMPORTANCE)
	return importance if importance in IMPORTANCES else DEFAULT_MODEL_SKILL_IMPORTANCE

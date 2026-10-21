# License: MIT
"""The Exploded View's site setting: which BOM Item field holds the callout number.

It lives in the Exploded View Settings Single. A drawing shows a number at each callout, and the BOM line that
number names keeps it in a field of its own. Hub Core does not know which field: a company names it here (its own
custom field, for example), and a hotspot is matched to the BOM lines whose field has the same value.
"""

import frappe
from frappe import _

SETTINGS = "Exploded View Settings"
BOM_ITEM = "BOM Item"
# The fields that hold a number as plain text, so two lines and a hotspot can be told to name the same one.
FIELD_TYPES = ("Data", "Int", "Small Text", "Select")


def callout_field() -> str:
	"""The fieldname the site chose, blank when it has chosen none."""
	return (frappe.db.get_single_value(SETTINGS, "callout_field") or "").strip()


def choices() -> list[dict]:
	"""The BOM Item fields the setting may name, as `{"label", "value"}` for the form's list."""
	return [
		{"label": f"{field.label or field.fieldname} ({field.fieldname})", "value": field.fieldname}
		for field in frappe.get_meta(BOM_ITEM).fields
		if field.fieldtype in FIELD_TYPES
	]


def check_field(fieldname: str) -> None:
	"""Throws unless `fieldname` is blank or one of the BOM Item fields in `choices`."""
	if fieldname and fieldname not in {choice["value"] for choice in choices()}:
		frappe.throw(
			_("{0} is not a text or number field of BOM Item, so it cannot hold the callout number.").format(
				fieldname
			)
		)

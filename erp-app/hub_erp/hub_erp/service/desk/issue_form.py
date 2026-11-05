# License: MIT
"""A new Issue opens in its full form, not in Desk's quick entry.

ERPNext marks Issue "Quick Entry", and Desk's quick entry shows only the mandatory fields: for an Issue, the Subject. So a case
made from a unit ("Issue +" on a Serial No) or from the summary on a Customer form lost its customer and its unit from sight, and the person
pressed "Edit Full Form" to name them. Turning Quick Entry off is a Property Setter, as Customize Form makes one. A site that has
a Property Setter for it, a company's choice, is left alone. It is done once (the site default `MADE`): Customize Form deletes
the Property Setter when a company turns Quick Entry on again, and the company keeps it on.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

ISSUE = "Issue"
MADE = "hub_erp_issue_full_form_made"


def apply_full_issue_form() -> bool:
	"""Turns Quick Entry off for Issue, once. Returns True when it did."""
	if frappe.db.get_default(MADE) or not frappe.db.exists("DocType", ISSUE):
		return False
	made = bool(frappe.get_meta(ISSUE).quick_entry) and not frappe.db.exists(
		"Property Setter", {"doc_type": ISSUE, "property": "quick_entry"}
	)
	if made:
		make_property_setter(ISSUE, None, "quick_entry", 0, "Check", for_doctype=True)
	frappe.db.set_default(MADE, "1")
	return made

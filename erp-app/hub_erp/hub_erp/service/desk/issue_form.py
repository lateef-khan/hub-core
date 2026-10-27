# License: MIT
"""A new Issue opens in its full form, not in Desk's quick entry.

ERPNext marks Issue "Quick Entry", and Desk's quick entry shows only the mandatory fields: for an Issue, the Subject. So a case
made from a unit ("Issue +" on a Serial No) or from Customer 360 lost its customer and its unit from sight, and the person
pressed "Edit Full Form" to name them. Turning Quick Entry off is a Property Setter, as Customize Form makes one. A site that has
a Property Setter for it, a company's choice, is left alone, so the company can turn it on again.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

ISSUE = "Issue"


def apply_full_issue_form() -> bool:
	"""Turns Quick Entry off for Issue, once. Returns True when it did."""
	if not frappe.db.exists("DocType", ISSUE) or not frappe.get_meta(ISSUE).quick_entry:
		return False
	if frappe.db.exists("Property Setter", {"doc_type": ISSUE, "property": "quick_entry"}):
		return False
	make_property_setter(ISSUE, None, "quick_entry", 0, "Check", for_doctype=True)
	return True

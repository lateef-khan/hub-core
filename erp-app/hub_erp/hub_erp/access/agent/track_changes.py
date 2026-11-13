# License: MIT
"""Turns on Frappe's Track Changes (a Version row for every edit) where ERPNext has it off and the agent can
make or change the record, so a later edit by the agent shows in the form's timeline.

It is a Property Setter, like turning it on in Customize Form. A DocType that already tracks changes, or that
has a Property Setter for it, a company's choice, is left alone.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

DOCTYPES = ("Warranty Claim", "Task", "Quotation", "Material Request", "Timesheet")


def apply_track_changes() -> list[str]:
	"""Returns the DocTypes it turned Track Changes on for."""
	changed = []
	for doctype in DOCTYPES:
		if not frappe.db.exists("DocType", doctype) or frappe.get_meta(doctype).track_changes:
			continue
		if frappe.db.exists("Property Setter", {"doc_type": doctype, "property": "track_changes"}):
			continue
		make_property_setter(doctype, None, "track_changes", 1, "Check", for_doctype=True)
		changed.append(doctype)
	return changed

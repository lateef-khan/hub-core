# License: MIT
"""What Ctrl+K finds: a unit by its owner, a return by its customer, a claim by its unit, and a contact by the start of its phone
number.

ERPNext's Global Search reads the fields that are marked "in global search", of the DocTypes that Global Search
Settings lists. A hit shows the document, so a Serial No hit shows its owner, an RMA is found by its customer and by
its number, and a Warranty Claim by its unit and its number. Two limits are not Frappe's to fix:

- Global Search matches the start of a word, and every phone number is stored in one form (`+1-5125550142`, written by
  `phone/hook.py`), so "5125550142" and "512555" find it, and "0142" does not. A Customer's number (`mobile_no`) is
  flagged by ERPNext; a Contact's numbers are the rows of its phone table, so the row's `phone` is flagged here, and
  Frappe puts each row of a flagged child field into its Contact's entry.
- The index is filled as documents are saved, so a field flagged today finds nothing in the documents already
  there. Each run that changes a flag rebuilds that DocType's entries.

A flag is a Property Setter, made once, so a company that clears the flag in Customize Form keeps it cleared.
"""

import frappe

from hub_erp.shared.ensure_document import ensure_document

# The DocTypes that Global Search finds by their number (`show_name_in_global_search`).
FOUND_BY_NAME = ("RMA", "Warranty Claim")

# The field of a child table that Ctrl+K finds its parent by: the parent DocType, then the child's DocType and field.
FLAGGED_CHILD_FIELDS = {"Contact": ("Contact Phone", "phone")}

# The fields that a hit should show or find a document by.
FLAGGED_FIELDS = {
	"Serial No": ("customer",),
	"RMA": ("customer", "customer_name"),
	"Warranty Claim": ("serial_no",),
}


def apply_search() -> list[str]:
	"""Makes the flags, and rebuilds the index of each DocType it changed. Returns the DocTypes it rebuilt."""
	from frappe.utils.global_search import rebuild_for_doctype

	changed = []
	for doctype in dict.fromkeys([*FLAGGED_FIELDS, *FOUND_BY_NAME]):
		made = [flag_field(doctype, fieldname) for fieldname in FLAGGED_FIELDS.get(doctype, ())]
		made.append(doctype in FOUND_BY_NAME and flag_name(doctype))
		if any(made):
			list_in_search_settings(doctype)
			changed.append(doctype)
	for parent, (child, fieldname) in FLAGGED_CHILD_FIELDS.items():
		if flag_field(child, fieldname):
			list_in_search_settings(parent)
			changed.append(parent)
	for doctype in changed:
		frappe.clear_cache(doctype=doctype)
		rebuild_for_doctype(doctype)
	return changed


def flag_field(doctype: str, fieldname: str) -> bool:
	"""Makes the Property Setter that puts the field in global search, once. Returns True when it made it."""
	if not frappe.get_meta(doctype).has_field(fieldname):
		return False
	return make_setter(doctype, fieldname, "in_global_search", "DocField")


def flag_name(doctype: str) -> bool:
	"""Makes the Property Setter that puts the DocType's number in global search, once."""
	return make_setter(doctype, None, "show_name_in_global_search", "DocType")


def make_setter(doctype: str, fieldname: str | None, prop: str, scope: str) -> bool:
	name = f"{doctype}-{fieldname or 'main'}-{prop}"
	if frappe.db.exists("Property Setter", name):
		return False
	ensure_document(
		"Property Setter",
		name,
		{
			"doctype_or_field": scope,
			"doc_type": doctype,
			"field_name": fieldname,
			"property": prop,
			"property_type": "Check",
			"value": "1",
		},
	)
	return True


def list_in_search_settings(doctype: str) -> None:
	"""Adds the DocType to the list in Global Search Settings, which holds the ones Global Search reads."""
	settings = frappe.get_doc("Global Search Settings")
	if any(row.document_type == doctype for row in settings.allowed_in_global_search):
		return
	settings.append("allowed_in_global_search", {"document_type": doctype})
	settings.save(ignore_permissions=True)

# License: MIT
"""What Ctrl+K finds: a unit by its owner, a return by its customer, a claim by its unit, and a customer or
contact by a phone number typed without spaces.

ERPNext's Global Search reads the fields that are marked "in global search", of the DocTypes that Global Search
Settings lists. A hit shows the document, so a Serial No hit shows its owner, an RMA is found by its customer and by
its number, and a Warranty Claim by its unit and its number. Two limits are not Frappe's to fix:

- Global Search matches whole words, and a phone number is stored as the person typed it ("+1 512 555 0142"), so
  "5125550142" finds nothing. Customer and Contact get a hidden `phone_digits` field, filled on save, that holds each
  number as digits, and as digits without a leading country code when it is longer than ten digits.
- The index is filled as documents are saved, so a field flagged today finds nothing in the documents already
  there. Each run that changes a flag, or fills a number, rebuilds that DocType's entries.

A flag is a Property Setter, made once, so a company that clears the flag in Customize Form keeps it cleared.
"""

import re

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after
from hub_erp.shared.ensure_document import ensure_document

CUSTOMER = "Customer"
CONTACT = "Contact"
PHONE_DIGITS = "phone_digits"
# A number longer than this has a country code in front.
NATIONAL_NUMBER_LENGTH = 10

# The DocTypes that Global Search finds by their number (`show_name_in_global_search`).
FOUND_BY_NAME = ("RMA", "Warranty Claim")

# The fields that a hit should show or find a document by.
FLAGGED_FIELDS = {
	"Serial No": ("customer",),
	"RMA": ("customer", "customer_name"),
	"Warranty Claim": ("serial_no",),
}


def digits_of(*numbers: str | None) -> str:
	"""The digits of each number, once each, joined by spaces. A number with a country code is followed by the
	number without it, so a search for either finds it.

	"+1 512 555 0142" gives "15125550142 5125550142"; "(512) 555-0142" gives "5125550142".
	"""
	found: list[str] = []
	for number in numbers:
		digits = re.sub(r"\D", "", number or "")
		if not digits:
			continue
		found.append(digits)
		if len(digits) > NATIONAL_NUMBER_LENGTH:
			found.append(digits[-NATIONAL_NUMBER_LENGTH:])
	return " ".join(dict.fromkeys(found))


def phones_of(doc) -> list[str | None]:
	"""Every number on a Customer (its primary contact's mobile) or a Contact (its mobile, phone and table rows)."""
	if doc.doctype == CUSTOMER:
		return [doc.get("mobile_no")]
	return [doc.get("mobile_no"), doc.get("phone"), *(row.get("phone") for row in doc.get("phone_nos") or [])]


def fill_phone_digits(doc, method: str | None = None) -> None:
	"""The `validate` hook of Customer and Contact."""
	doc.set(PHONE_DIGITS, digits_of(*phones_of(doc)))


def phone_fields() -> list[dict]:
	return [
		{
			"fieldname": PHONE_DIGITS,
			"fieldtype": "Data",
			"label": "Phone Digits",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"in_global_search": 1,
			"description": "Filled on save, so Ctrl+K finds the number typed without spaces.",
		}
	]


def apply_search() -> list[str]:
	"""Makes the flags and the `phone_digits` fields, fills the numbers of the records that are there, and rebuilds
	the index of each DocType it changed. Returns the DocTypes it rebuilt."""
	create_custom_fields(
		{CUSTOMER: after(phone_fields(), "mobile_no"), CONTACT: after(phone_fields(), "mobile_no")}
	)
	from frappe.utils.global_search import rebuild_for_doctype

	changed = []
	for doctype in dict.fromkeys([*FLAGGED_FIELDS, *FOUND_BY_NAME]):
		made = [flag_field(doctype, fieldname) for fieldname in FLAGGED_FIELDS.get(doctype, ())]
		made.append(doctype in FOUND_BY_NAME and flag_name(doctype))
		if any(made):
			list_in_search_settings(doctype)
			changed.append(doctype)
	changed += [doctype for doctype in (CUSTOMER, CONTACT) if fill_stored_numbers(doctype)]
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


def fill_stored_numbers(doctype: str) -> bool:
	"""Writes `phone_digits` on each record whose stored value is not the one its numbers give, with no save and no
	new `modified`. Returns True when it wrote any."""
	if doctype == CUSTOMER:
		records = frappe.get_all(CUSTOMER, fields=["name", "mobile_no", PHONE_DIGITS])
		numbers = {record.name: [record.mobile_no] for record in records}
	else:
		records = frappe.get_all(CONTACT, fields=["name", "mobile_no", "phone", PHONE_DIGITS])
		numbers = {record.name: [record.mobile_no, record.phone] for record in records}
		for row in frappe.get_all(
			"Contact Phone", filters={"parenttype": CONTACT}, fields=["parent", "phone"]
		):
			numbers.setdefault(row.parent, []).append(row.phone)
	wrote = False
	for record in records:
		wanted = digits_of(*numbers[record.name])
		if (record.get(PHONE_DIGITS) or "") != wanted:
			frappe.db.set_value(doctype, record.name, PHONE_DIGITS, wanted, update_modified=False)
			wrote = True
	return wrote

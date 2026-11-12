# License: MIT
"""The Serial No search: a serial is found by the start of its number, and shows its model and its customer.

A Link field to Serial No (the Serial No box of an Issue, and the search of "Pick a serial") asks Frappe's link search, and
Frappe's own search matches the typed text anywhere in the number and in every search field (`LIKE '%text%'`). That cannot use
an index, so it reads the whole table (about 470,000 serials on a busy site, 4.8 seconds a call). `standard_queries` in
hooks.py gives Serial No `serial_no_query` instead: it matches the number only, from its start (`name LIKE 'text%'`, which
uses the primary key), and a serial that is exactly what was typed sorts first. The model and the customer are for the person
to read, not to search by.

The Serial No search fields (Customize Form) name what is shown under each number. `apply_serial_search` adds `item_code`,
`item_name` and `customer` to the ones the site has, once (the site default `ADDED`). A field a user took out in Customize Form
stays out, and a field a user added stays in.
"""

import frappe
from frappe import _
from frappe.desk.search import validate_ignore_user_permissions

from hub_erp.shared.ensure_document import ensure_document

SERIAL_NO = "Serial No"
SEARCH_FIELDS = "search_fields"
# Frappe names a DocType-level Property Setter `<DocType>-main-<property>` (property_setter.py `autoname`).
SETTER = "Serial No-main-search_fields"
ADDED = "hub_erp_serial_no_search_fields_added"
WANTED = ("item_code", "item_name", "customer")


def apply_serial_search() -> bool:
	"""Adds the model and the customer to the Serial No search fields, once. Returns True when it wrote them."""
	if frappe.db.get_default(ADDED) or not frappe.db.exists("DocType", SERIAL_NO):
		return False

	frappe.db.set_default(ADDED, "1")

	kept = split_fields(current_search_fields())
	missing = [name for name in WANTED if name not in kept]
	if not missing:
		return False

	ensure_document(
		"Property Setter",
		SETTER,
		{
			"doc_type": SERIAL_NO,
			"doctype_or_field": "DocType",
			"property": SEARCH_FIELDS,
			"property_type": "Data",
			"value": ",".join(kept + missing),
		},
	)
	frappe.clear_cache(doctype=SERIAL_NO)

	return True


def current_search_fields() -> str:
	"""The search fields the site uses now: a Property Setter's value, else the Serial No DocType's own."""
	setter = frappe.db.get_value("Property Setter", SETTER, "value")
	if setter is not None:
		return setter
	return frappe.db.get_value("DocType", SERIAL_NO, SEARCH_FIELDS) or ""


def split_fields(search_fields: str) -> list[str]:
	"""Frappe reads the list as comma-separated names with the spaces around each one dropped."""
	return [name.strip() for name in search_fields.split(",") if name.strip()]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def serial_no_query(
	doctype,
	txt,
	searchfield,
	start,
	page_len,
	filters=None,
	as_dict=False,
	reference_doctype=None,
	ignore_user_permissions=False,
	link_fieldname=None,
):
	"""Frappe's link search of Serial No (`standard_queries`): the serials whose number starts with `txt`, in number order.

	The serial that is exactly `txt` is the first of them, as a number sorts before every longer number it starts. The caller's
	filters, page and rights are Frappe's own (`get_list`: User Permissions and role permissions). The columns after the number
	are the site's search fields, shown under it.

	The function is also its own endpoint, so it checks what `search_widget` checks before it calls a standard query: it
	searches Serial No only, and User Permissions are skipped only for a link field that is marked to skip them.
	"""
	if doctype != SERIAL_NO:
		frappe.throw(_("This search finds a Serial No only."), frappe.PermissionError)

	if ignore_user_permissions:
		ignore_user_permissions = bool(
			reference_doctype
			and link_fieldname
			and validate_ignore_user_permissions(reference_doctype, link_fieldname, doctype)
		)

	meta = frappe.get_meta(doctype)
	shown = [
		name for name in split_fields(meta.search_fields or "") if name != "name" and meta.has_field(name)
	]
	# A typed "%" would be a wildcard, and one at the start reads the whole table. "_" cannot be told from a wildcard: Frappe's
	# `like` filter doubles a backslash, so it cannot be escaped; it stands for any one character.
	typed = (txt or "").replace("%", "").strip()

	return frappe.get_list(
		doctype,
		filters=[*as_filter_list(doctype, filters), [doctype, "name", "like", f"{typed}%"]],
		fields=["name", *shown],
		order_by="name asc",
		limit_start=start,
		limit_page_length=page_len,
		reference_doctype=reference_doctype,
		ignore_user_permissions=ignore_user_permissions,
		as_list=not as_dict,
	)


def as_filter_list(doctype: str, filters) -> list:
	"""The caller's filters as `[doctype, field, operator, value]` rows: a dict is `{field: value}` or `{field: [operator, value]}`."""
	if not filters:
		return []
	if isinstance(filters, dict):
		return [
			[doctype, field, *(value if isinstance(value, list | tuple) else ("=", value))]
			for field, value in filters.items()
		]
	return list(filters)

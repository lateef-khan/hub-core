# License: MIT
"""The framework's link search of a DocType that has a search rule.

A Link box with no `query` of its own asks `frappe.desk.search.search_link`, and the search router (`router.py`) hands a
DocType with a rule to this query. The framework's own search matches the text anywhere in the name and in every search field (`LIKE '%text%'`), then
sorts by relevance: no index can serve that, so a big table is read whole (4.8 seconds a call on 470,000 serials).
`link_query` finds by the rule instead (`engine.find`), where each part reads an index.

The columns are the ones the framework's own search gives: the name, the title field, then the search fields (Customize Form), for
the person to read and not to search by. A search field the DocType does not have is left out. As in the framework's own search, a
disabled document is left out unless the caller's filters hold `include_disabled`.
"""

import frappe
from frappe import _
from frappe.desk.search import validate_ignore_user_permissions

from hub_erp.search import engine
from hub_erp.search.rules import rule_of

INCLUDE_DISABLED = "include_disabled"


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def link_query(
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
	"""The page of the documents of `doctype` that `txt` finds by its rule, as rows of the shown columns (dicts when the caller
	asks for dicts). The caller's filters, page and rights are the framework's own (`get_list`).

	The function is also its own endpoint, so it checks what `search_widget` checks before it calls a standard query: it
	searches a DocType with a rule only, and User Permissions are skipped only for a link field that is marked to skip them.
	"""
	rule = rule_of(doctype)
	if rule is None:
		frappe.throw(_("This search finds only a DocType that has a search rule."), frappe.PermissionError)

	if ignore_user_permissions:
		ignore_user_permissions = bool(
			reference_doctype
			and link_fieldname
			and validate_ignore_user_permissions(reference_doctype, link_fieldname, doctype)
		)

	meta = frappe.get_meta(doctype)
	fields = engine.shown_fields(meta, searchfield)
	rows = engine.find(
		doctype,
		txt,
		enabled_only(meta, doctype, filters),
		start,
		page_len,
		fields,
		rule=rule,
		reference_doctype=reference_doctype,
		ignore_user_permissions=ignore_user_permissions,
	)

	if as_dict:
		return rows
	return [tuple(row.get(field) for field in fields) for row in rows]


def enabled_only(meta, doctype: str, filters) -> list:
	"""The caller's filters, and, unless they hold `include_disabled`, the ones that leave a disabled document out."""
	include_disabled = False
	if isinstance(filters, dict):
		include_disabled = filters.get(INCLUDE_DISABLED) in (1, "1", True)
		filters = {key: value for key, value in filters.items() if key != INCLUDE_DISABLED}

	rows = engine.as_filter_list(doctype, filters)
	if include_disabled:
		return rows

	if is_check(meta, "enabled"):
		rows.append([doctype, "enabled", "=", 1])
	if is_check(meta, "disabled"):
		rows.append([doctype, "disabled", "!=", 1])

	return rows


def is_check(meta, fieldname: str) -> bool:
	field = meta.get_field(fieldname)
	return bool(field) and field.fieldtype == "Check"

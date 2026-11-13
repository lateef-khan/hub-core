# License: MIT
"""The one door of every Link box search (docs/search.md, "One door").

A Link box asks Frappe's `frappe.desk.search.search_link` over HTTP; the Advanced Search and Add Multiple dialogs ask
`frappe.desk.search.search_widget`. hooks.py `override_whitelisted_methods` sends both calls here. The router only picks
the query the search runs, then hands the call to Frappe's own function with every other argument as it came:

- An Item box with no query of its own runs the system's Item search (`item_query`, which reads the Item Search Index),
  as the Item boxes of the sales and purchase lines already do. A box whose filters name what that search always leaves
  out (templates, disabled or end-of-life Items) keeps Frappe's own search, so it still finds them.
- A box of a DocType with a search rule (`rules.py`) and no query of its own runs the rule (`link_query`).
- Every other box, every box that names its own query, and Frappe's check that a typed value is one the box allows
  (`for_link_validation`) run as they would without Hub Core.

The signatures copy Frappe's (v16.54). Frappe drops an argument the router does not name before it calls the router, so
a new argument in a later Frappe needs a line here.
"""

import json

import frappe
from frappe.desk import search as frappe_search

from hub_erp.search.rules import rule_of

ITEM = "Item"
ITEM_QUERY = "erpnext.controllers.queries.item_query"
RULE_QUERY = "hub_erp.search.link_query.link_query"

# The Items the system's Item search always leaves out are found by these fields.
LEFT_OUT_BY_ITEM_QUERY = ("has_variants", "disabled", "end_of_life", "include_disabled")


@frappe.whitelist()
def search_link(
	doctype: str,
	txt: str,
	query: str | None = None,
	filters: str | dict | list | None = None,
	page_length: int = 10,
	searchfield: str | None = None,
	reference_doctype: str | None = None,
	ignore_user_permissions: bool = False,
	*,
	link_fieldname: str | None = None,
):
	"""Frappe's `search_link`, with the query `query_for` picks."""
	return frappe_search.search_link(
		doctype=doctype,
		txt=txt,
		query=query_for(doctype, query, filters),
		filters=filters,
		page_length=page_length,
		searchfield=searchfield,
		reference_doctype=reference_doctype,
		ignore_user_permissions=ignore_user_permissions,
		link_fieldname=link_fieldname,
	)


@frappe.whitelist()
def search_widget(
	doctype: str,
	txt: str,
	query: str | None = None,
	searchfield: str | None = None,
	start: int = 0,
	page_length: int = 10,
	filters: str | None | dict | list = None,
	filter_fields: str | None = None,
	as_dict: bool = False,
	reference_doctype: str | None = None,
	ignore_user_permissions: bool = False,
	*,
	link_fieldname: str | None = None,
	for_link_validation: bool = False,
	query_filters_as_dict: bool = False,
):
	"""Frappe's `search_widget`, with the query `query_for` picks."""
	return frappe_search.search_widget(
		doctype=doctype,
		txt=txt,
		query=query_for(doctype, query, filters, for_link_validation),
		searchfield=searchfield,
		start=start,
		page_length=page_length,
		filters=filters,
		filter_fields=filter_fields,
		as_dict=as_dict,
		reference_doctype=reference_doctype,
		ignore_user_permissions=ignore_user_permissions,
		link_fieldname=link_fieldname,
		for_link_validation=for_link_validation,
		query_filters_as_dict=query_filters_as_dict,
	)


def query_for(doctype: str, query: str | None, filters, for_link_validation: bool = False) -> str | None:
	"""The query a box's search runs: its own when it names one, the system's Item search or the DocType's rule when it
	names none, and None (Frappe's own search) for everything else."""
	if query or for_link_validation:
		return query

	if doctype == ITEM:
		return None if names_any(filters, LEFT_OUT_BY_ITEM_QUERY) else ITEM_QUERY

	if rule_of(doctype) is not None:
		return RULE_QUERY

	return None


def names_any(filters, fieldnames: tuple[str, ...]) -> bool:
	"""Whether a box's filters (a dict, a list of `[doctype, field, operator, value]` or `[field, operator, value]`, or
	either as JSON) filter on one of `fieldnames`."""
	if isinstance(filters, str):
		filters = json.loads(filters) if filters else None

	if isinstance(filters, dict):
		named = set(filters)
	else:
		named = {
			row[1] if len(row) > 3 else row[0]
			for row in filters or ()
			if isinstance(row, list | tuple) and row
		}

	return not named.isdisjoint(fieldnames)

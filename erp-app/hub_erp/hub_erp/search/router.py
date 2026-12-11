# License: MIT
"""The one door of every Link box search (docs/erp-app/search/who-asks.md, "One door").

A Link box asks the framework's `frappe.desk.search.search_link` over HTTP; the Advanced Search and Add Multiple dialogs ask
`frappe.desk.search.search_widget`. hooks.py `override_whitelisted_methods` sends both calls here. The router only picks
the query the search runs, then hands the call to the framework's own function with every other argument as it came:

- A box of a DocType with a search rule (`rules.py`) and no query of its own runs the rule (`link_query`). An Item box
  with no query runs the Item rule, which also finds templates and disabled Items by the start of their code.
- Every other box, every box that names its own query, and the framework's check that a typed value is one the box allows
  (`for_link_validation`) run as they would without Hub Core.

The signatures copy the framework's (v16.54). The framework drops an argument the router does not name before it calls the router, so
a new argument in a later the framework needs a line here.
"""

import frappe
from frappe.desk import search as frappe_search

from hub_erp.search.rules import rule_of

RULE_QUERY = "hub_erp.search.link_query.link_query"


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
	"""The framework's `search_link`, with the query `query_for` picks."""
	return frappe_search.search_link(
		doctype=doctype,
		txt=txt,
		query=query_for(doctype, query),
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
	"""The framework's `search_widget`, with the query `query_for` picks."""
	return frappe_search.search_widget(
		doctype=doctype,
		txt=txt,
		query=query_for(doctype, query, for_link_validation),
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


def query_for(doctype: str, query: str | None, for_link_validation: bool = False) -> str | None:
	"""The query a box's search runs: its own when it names one, the DocType's rule when it names none, and None (the framework's
	own search) for everything else."""
	if query or for_link_validation:
		return query

	if rule_of(doctype) is not None:
		return RULE_QUERY

	return None

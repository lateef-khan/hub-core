# License: MIT
"""The router hands every search to Frappe's own `search_link` / `search_widget` (a fake here) and picks only the query.
The arguments are the ones a box sends (Frappe v16.54 `link.js`, ERPNext v16.50 `sales_common.js`)."""

from unittest import mock

import pytest

from hub_erp.search import router

ITEM_QUERY = "erpnext.controllers.queries.item_query"
RULE_QUERY = "hub_erp.search.link_query.link_query"


@pytest.fixture
def frappe_search():
	with (
		mock.patch.object(router, "frappe_search") as frappe_search,
		mock.patch("hub_erp.search.rules.hook_functions", return_value=[]),
	):
		yield frappe_search


def link_box(**sent):
	"""What a Link box sends to `search_link`, with Frappe's defaults for what it leaves out."""
	return {
		"doctype": "Item",
		"txt": "bolt",
		"query": None,
		"filters": None,
		"page_length": 10,
		"searchfield": None,
		"reference_doctype": None,
		"ignore_user_permissions": False,
		"link_fieldname": None,
	} | sent


def dialog(**sent):
	"""What the Advanced Search or Add Multiple dialog sends to `search_widget`, with Frappe's defaults."""
	return {
		"doctype": "Item",
		"txt": "bolt",
		"query": None,
		"searchfield": None,
		"start": 0,
		"page_length": 10,
		"filters": None,
		"filter_fields": None,
		"as_dict": False,
		"reference_doctype": None,
		"ignore_user_permissions": False,
		"link_fieldname": None,
		"for_link_validation": False,
		"query_filters_as_dict": False,
	} | sent


def test_a_sales_line_item_box_runs_the_system_item_search_with_everything_it_sent(frappe_search):
	sent = link_box(
		query=ITEM_QUERY,
		filters='{"is_sales_item": 1, "customer": "CUST-1", "has_variants": 0}',
		reference_doctype="Sales Order Item",
		link_fieldname="item_code",
	)

	answer = router.search_link(**sent)

	frappe_search.search_link.assert_called_once_with(**sent)
	assert answer is frappe_search.search_link.return_value


def test_an_item_box_with_no_query_runs_the_system_item_search(frappe_search):
	sent = link_box(
		filters={"is_stock_item": 1}, reference_doctype="Installation Note Item", link_fieldname="item_code"
	)

	router.search_link(**sent)

	frappe_search.search_link.assert_called_once_with(**sent | {"query": ITEM_QUERY})


@pytest.mark.parametrize(
	"filters",
	[
		{"has_variants": 1},
		'{"disabled": 1}',
		[["Item", "end_of_life", "<", "2026-01-01"]],
		'[["include_disabled", "=", 1]]',
	],
)
def test_an_item_box_that_filters_on_what_the_system_item_search_leaves_out_keeps_frappes_own_search(
	frappe_search, filters
):
	sent = link_box(filters=filters)

	router.search_link(**sent)

	frappe_search.search_link.assert_called_once_with(**sent)


def test_an_item_box_with_its_own_query_keeps_it(frappe_search):
	sent = link_box(query="erpnext.manufacturing.doctype.bom.bom.item_query", filters={"is_stock_item": 1})

	router.search_link(**sent)

	frappe_search.search_link.assert_called_once_with(**sent)


def test_a_box_of_a_doctype_with_a_rule_runs_the_rule(frappe_search):
	sent = link_box(
		doctype="Serial No", txt="T85", reference_doctype="Warranty Claim", link_fieldname="serial_no"
	)

	router.search_link(**sent)

	frappe_search.search_link.assert_called_once_with(**sent | {"query": RULE_QUERY})


def test_a_box_of_a_doctype_with_a_rule_and_its_own_query_keeps_its_query(frappe_search):
	sent = link_box(doctype="Customer", txt="Jane", query="erpnext.controllers.queries.customer_query")

	router.search_link(**sent)

	frappe_search.search_link.assert_called_once_with(**sent)


def test_a_box_of_a_doctype_with_no_rule_gets_frappes_own_search_with_everything_it_sent(frappe_search):
	sent = link_box(
		doctype="Bike",
		txt="red",
		filters=[["Bike", "colour", "=", "red"]],
		page_length=20,
		searchfield="bike_name",
		reference_doctype="Bike Order",
		ignore_user_permissions=True,
		link_fieldname="bike",
	)

	router.search_link(**sent)

	frappe_search.search_link.assert_called_once_with(**sent)


def test_the_advanced_search_of_a_doctype_with_a_rule_runs_the_rule_with_everything_it_sent(frappe_search):
	sent = dialog(
		doctype="Serial No", txt="T85", start=20, page_length=20, as_dict=True, filter_fields='["customer"]'
	)

	router.search_widget(**sent)

	frappe_search.search_widget.assert_called_once_with(**sent | {"query": RULE_QUERY})


def test_the_add_multiple_dialog_of_an_item_box_runs_its_query(frappe_search):
	sent = dialog(query=ITEM_QUERY, filters={"is_purchase_item": 1}, query_filters_as_dict=True)

	router.search_widget(**sent)

	frappe_search.search_widget.assert_called_once_with(**sent)


@pytest.mark.parametrize("doctype", ["Item", "Serial No", "Bike"])
def test_the_check_that_a_typed_value_is_allowed_gets_frappes_own_search(frappe_search, doctype):
	sent = dialog(doctype=doctype, txt="T85-1", for_link_validation=True)

	router.search_widget(**sent)

	frappe_search.search_widget.assert_called_once_with(**sent)

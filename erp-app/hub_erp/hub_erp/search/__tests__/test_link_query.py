# License: MIT

from unittest import mock

import pytest

from hub_erp.search import engine, link_query
from hub_erp.search.__tests__.fake_site import FakeSite, Meta


@pytest.fixture
def site():
	site = FakeSite()
	site.metas["Serial No"] = Meta(
		{"item_code": "Link", "item_name": "Data", "customer": "Link"},
		search_fields="item_code,item_name,customer",
	)
	site.metas["Customer"] = Meta(
		{"customer_name": "Data", "customer_group": "Link", "disabled": "Check"},
		title_field="customer_name",
		search_fields="customer_group",
	)
	site.metas["Warranty Coverage"] = Meta(
		{"serial_no": "Link", "customer": "Link", "coverage_item": "Link"},
		search_fields="serial_no,customer,coverage_item",
	)
	site.metas["Item"] = Meta(
		{"item_name": "Data", "has_variants": "Check", "disabled": "Check", "end_of_life": "Date"},
		title_field="item_name",
	)
	with site.serving(engine, link_query):
		yield site


def search(doctype, txt, start=0, page_len=10, filters=None, **more):
	return link_query.link_query(doctype, txt, "name", start, page_len, filters or {}, **more)


def test_a_serial_is_found_by_the_start_of_its_number_with_its_model_and_customer_shown(site):
	site.add("Serial No", "T85-1", item_code="T85", item_name="T85 Treadmill", customer="Jane")
	site.add("Serial No", "E35-1", item_code="E35", item_name="E35 Elliptical", customer="Jane")

	assert search("Serial No", "T85") == [("T85-1", "T85", "T85 Treadmill", "Jane")]


def test_the_rows_are_dicts_when_the_caller_asks_for_dicts(site):
	site.add("Serial No", "T85-1", item_code="T85", item_name="T85 Treadmill", customer="Jane")

	assert search("Serial No", "T85", as_dict=True) == [
		{"name": "T85-1", "item_code": "T85", "item_name": "T85 Treadmill", "customer": "Jane"}
	]


def test_a_search_field_the_doctype_does_not_have_is_not_asked_for(site):
	site.metas["Serial No"].search_fields = "item_code, name, gone_field"
	site.add("Serial No", "T85-1", item_code="T85")

	assert search("Serial No", "T85") == [("T85-1", "T85")]


def test_the_title_comes_second_for_frappe_to_show_as_the_label(site):
	site.add("Customer", "CUST-0001", customer_name="Jane Alvarez", customer_group="Retail")

	assert search("Customer", "CUST") == [("CUST-0001", "Jane Alvarez", "Retail")]


def test_a_disabled_document_is_left_out_unless_the_caller_includes_it(site):
	site.add("Customer", "CUST-0001", customer_name="Jane Alvarez", disabled=0)
	site.add("Customer", "CUST-0002", customer_name="Old Gym", disabled=1)

	assert [row[0] for row in search("Customer", "CUST")] == ["CUST-0001"]
	assert [row[0] for row in search("Customer", "CUST", filters={"include_disabled": 1})] == [
		"CUST-0001",
		"CUST-0002",
	]


def test_the_page_and_the_filters_of_the_caller_are_kept(site):
	for n in range(1, 6):
		site.add("Serial No", f"T85-{n}", customer="Jane" if n % 2 else "Peak")

	assert [
		row[0] for row in search("Serial No", "T85", start=1, page_len=2, filters={"customer": "Jane"})
	] == [
		"T85-3",
		"T85-5",
	]


def test_user_permissions_are_skipped_only_for_a_link_field_marked_to_skip_them(site):
	site.add("Serial No", "T85-1")
	with mock.patch.object(link_query, "validate_ignore_user_permissions", return_value=True) as validate:
		search(
			"Serial No",
			"T85",
			ignore_user_permissions=True,
			reference_doctype="Issue",
			link_fieldname="serial_no",
		)

	validate.assert_called_once_with("Issue", "serial_no", "Serial No")
	assert site.reads[-1][2]["ignore_user_permissions"] is True
	assert site.reads[-1][2]["reference_doctype"] == "Issue"


def test_a_call_that_names_no_link_field_keeps_the_user_permissions(site):
	site.add("Serial No", "T85-1")
	with mock.patch.object(link_query, "validate_ignore_user_permissions", return_value=True):
		search("Serial No", "", page_len=100000, ignore_user_permissions=True)

	assert site.reads[-1][2]["ignore_user_permissions"] is False


def test_a_doctype_with_no_rule_is_refused(site):
	with pytest.raises(PermissionError):
		search("Bike", "")

	assert site.reads == []


def test_a_coverage_is_found_by_its_number_then_by_the_start_of_its_serial_with_what_it_covers_shown(site):
	site.add("Warranty Coverage", "WC-0001", serial_no="T85-1", customer="Jane", coverage_item="FRAME")
	site.add("Warranty Coverage", "WC-0002", serial_no="WC-7", customer="Jane", coverage_item="MOTOR")
	site.add("Warranty Coverage", "WC-0003", serial_no="E35-1", customer="T85 Gym", coverage_item="FRAME")

	assert search("Warranty Coverage", "T85") == [("WC-0001", "T85-1", "Jane", "FRAME")]
	assert [row[0] for row in search("Warranty Coverage", "WC")] == ["WC-0001", "WC-0002", "WC-0003"]
	assert search("Warranty Coverage", "85-1") == []


ITEM_INDEX = "erpnext.stock.doctype.item.item_search.get_item_search_candidates"


def test_an_item_box_finds_a_template_by_the_start_of_its_code_and_an_end_of_life_item_through_the_index(
	site,
):
	site.add("Item", "T85", item_name="T85 Treadmill", has_variants=1)
	site.add("Item", "T85-BLUE", item_name="T85 Treadmill, blue", end_of_life="2020-01-01")
	site.item_search_index(ITEM_INDEX)

	assert search("Item", "T85") == [("T85", "T85 Treadmill"), ("T85-BLUE", "T85 Treadmill, blue")]
	assert search("Item", "blue") == [("T85-BLUE", "T85 Treadmill, blue")]


def test_an_item_box_leaves_a_disabled_item_out_unless_the_caller_includes_it(site):
	site.add("Item", "T85-OLD", item_name="Old T85", disabled=1)
	site.item_search_index(ITEM_INDEX)

	assert search("Item", "T85") == []
	assert search("Item", "T85", filters={"include_disabled": 1}) == [("T85-OLD", "Old T85")]

# License: MIT

import re
import sqlite3
from datetime import datetime
from unittest import mock

import pytest

from hub_erp.item_explorer import boms as module
from hub_erp.item_explorer.types.bom_version import BomVersion
from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import FakeSite, like


@pytest.fixture(autouse=True)
def translate():
	with mock.patch.object(module, "_", side_effect=lambda text: text):
		yield


def test_version_is_the_number_after_the_item_in_erpnexts_own_name():
	assert module.version_of("BOM-F63-002", "F63") == "002"


def test_version_is_not_taken_from_an_item_code_that_ends_in_digits():
	assert module.version_of("BOM-1001234-001", "1001234") == "001"


def test_an_amended_bom_shows_which_amendment_it_is():
	assert module.version_of("BOM-F63-001-1", "F63") == "001 (amended 1)"


def test_a_renamed_bom_has_no_version():
	assert module.version_of("F63 spring 2026", "F63") == ""
	assert module.version_of("BOM-F63-final", "F63") == ""


@pytest.mark.parametrize(
	("docstatus", "is_default", "is_active", "state"),
	[
		(1, 1, 1, "Default"),
		(1, 0, 1, "Active"),
		(1, 0, 0, "Inactive"),
		(2, 1, 1, "Cancelled"),
		(0, 1, 1, "Draft"),
	],
)
def test_state(docstatus, is_default, is_active, state):
	assert module.state_of(docstatus, is_default, is_active) == state


def bom_row(**values):
	return {
		"name": "BOM-F63-002",
		"item": "F63",
		"item_name": "Sole F63",
		"creation": datetime(2026, 10, 15, 9, 30),
		"docstatus": 1,
		"is_default": 1,
		"is_active": 1,
		**values,
	}


def test_the_picker_choice_is_the_item_over_the_bom_number_version_created_and_state():
	assert (
		module.label(module.describe(bom_row())) == "F63 Sole F63\nBOM-F63-002 · v002 · 2026-10-15 · Default"
	)


def test_the_choice_leaves_out_a_version_a_renamed_bom_does_not_have():
	bom = BomVersion("My BOM", "F63", "F63", "", "2026-10-15", "Active")
	assert module.label(bom) == "F63\nMy BOM · 2026-10-15 · Active"


USER_PERMISSIONS = " and (`tabBOM`.`company` in ('Test Company'))"


def search(txt, filters=None):
	site = FakeSite()
	site.item_search_index(ITEM_INDEX)
	with (
		site.serving(engine),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_match_cond", return_value=USER_PERMISSIONS) as match,
	):
		frappe.db.sql.return_value = [bom_row()]
		found = module.search_boms(txt, 20, 10, filters)
	match.assert_called_once_with("BOM")
	return found, frappe.db.sql.call_args


def test_the_search_returns_the_name_and_the_label():
	found, _call = search("")
	assert found == [("BOM-F63-002", "F63 Sole F63\nBOM-F63-002 · v002 · 2026-10-15 · Default")]


def test_the_search_keeps_to_the_boms_the_user_may_read():
	_found, call = search("BOM-F63")
	assert USER_PERMISSIONS in call.args[0]


def test_only_submitted_boms_unless_the_filter_says_otherwise():
	_found, call = search("")
	assert call.args[1]["docstatus"] == 1
	_found, call = search("", {"docstatus": 2})
	assert call.args[1]["docstatus"] == 2


def test_the_filters_limit_the_item_and_other_names_are_ignored():
	_found, call = search("", {"item": "F63", "creation": "x; DROP TABLE"})
	query, params = call.args
	assert "AND `tabBOM`.item = %(item)s" in query and params["item"] == "F63"
	assert "creation = " not in query and "creation" not in params


ITEM_INDEX = "erpnext.stock.doctype.item.item_search.get_item_search_candidates"


def found_boms(txt, *, built=True, filters=None):
	"""The BOM numbers `search_boms` finds on a database of six BOMs, its query run as MariaDB would run it: the Items
	in ERPNext's Item Search Index, and Test Company's BOMs the only ones the user may read."""
	db = sqlite3.connect(":memory:")
	db.row_factory = sqlite3.Row
	# MariaDB's LIKE: `%` and `_` are wildcards, a backslash makes the next character plain, case is ignored.
	db.create_function("like", 2, lambda pattern, value: like(value, pattern))
	db.execute(
		"CREATE TABLE `tabBOM` (name, item, item_name, creation, docstatus, is_default, is_active, company)"
	)
	db.execute("CREATE TABLE `tabItem` (name)")
	db.executemany(
		"INSERT INTO `tabBOM` VALUES (?, ?, ?, ?, 1, 1, 1, ?)",
		[
			("BOM-F63-001", "F63", "Sole F63", "2026-10-15 09:30:00", "Test Company"),
			("BOM-F63-002", "F63", "Sole F63", "2026-11-02 09:30:00", "Test Company"),
			("BOM-F80-001", "F80", "Sole F80", "2026-10-16 09:30:00", "Other Company"),
			("BOM-HEX-50%-001", "HEX-50%", "Hex bolt", "2026-10-16 09:30:00", "Test Company"),
			("BOM-HEX-500-001", "HEX-500", "Hex bolt", "2026-10-16 09:30:00", "Test Company"),
			("BOM-F90-001", "F90", "Sole F90 frame", "2026-09-01 09:30:00", "Test Company"),
		],
	)
	site = FakeSite()
	for code, name in {
		"F63": "Sole F63",
		"F80": "Sole F80",
		"HEX-50%": "Hex bolt",
		"HEX-500": "Hex bolt",
	}.items():
		site.add("Item", code, item_name=name)
	# A template: ERPNext's Item Search Index leaves it out.
	site.add("Item", "F90", item_name="Sole F90 frame", has_variants=1)
	site.item_search_index(ITEM_INDEX, built=built)
	db.executemany("INSERT INTO `tabItem` VALUES (?)", [(row["name"],) for row in site.tables["Item"]])

	def sql(query, params, as_dict):
		names = {}
		for key, value in params.items():
			if isinstance(value, tuple):
				names.update({f"{key}{n}": item for n, item in enumerate(value)})
				query = query.replace(
					f"%({key})s", "(" + ", ".join(f":{key}{n}" for n in range(len(value))) + ")"
				)
		query = re.sub(r"%\((\w+)\)s", r":\1", query)
		return [dict(row) for row in db.execute(query, {**params, **names})]

	with (
		site.serving(engine),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_match_cond", return_value=USER_PERMISSIONS),
	):
		frappe.db.sql.side_effect = sql
		return [name for name, _label in module.search_boms(txt, 0, 10, filters)]


def test_a_bom_is_found_by_its_item_code_or_name_anywhere_through_the_item_index():
	assert found_boms("ole f6") == ["BOM-F63-002", "BOM-F63-001"]
	assert found_boms("f63") == ["BOM-F63-002", "BOM-F63-001"]


def test_a_templates_bom_is_found_by_the_start_of_the_templates_code_only():
	assert found_boms("f90") == ["BOM-F90-001"]
	assert found_boms("ole f9") == []


def test_a_bom_is_found_by_the_start_of_its_number():
	assert found_boms("BOM-F63-00") == ["BOM-F63-002", "BOM-F63-001"]
	assert found_boms("F63-001") == []


def test_a_month_or_a_day_finds_the_boms_created_in_it():
	assert found_boms("f63 2026-10") == ["BOM-F63-001"]
	assert found_boms("2026-11-02") == ["BOM-F63-002"]


def test_a_percent_sign_in_the_text_is_matched_as_typed():
	assert found_boms("HEX-50%") == ["BOM-HEX-50%-001"]


def test_a_bom_is_found_by_its_item_in_the_item_table_when_the_item_index_cannot_answer():
	assert found_boms("ole f6", built=False) == ["BOM-F63-002", "BOM-F63-001"]
	assert found_boms("f63", built=False) == ["BOM-F63-002", "BOM-F63-001"]
	assert found_boms("BOM-F63-001", built=False) == ["BOM-F63-001"]


def test_a_text_shorter_than_three_characters_finds_a_bom_by_its_number_only():
	assert found_boms("f6") == []
	assert found_boms("BO") == [
		"BOM-F63-002",
		"BOM-F63-001",
		"BOM-F90-001",
		"BOM-HEX-50%-001",
		"BOM-HEX-500-001",
	]


def test_the_permission_conditions_run_against_the_bom_table_and_keep_its_rows():
	assert found_boms("sole", filters={"is_active": 1}) == ["BOM-F63-002", "BOM-F63-001"]

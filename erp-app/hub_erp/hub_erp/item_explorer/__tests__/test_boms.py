# License: MIT

import re
import sqlite3
from datetime import datetime
from unittest import mock

import pytest

from hub_erp.item_explorer import boms as module
from hub_erp.item_explorer.types.bom_version import BomVersion
from hub_erp.search.__tests__.fake_site import like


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
	with (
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


def test_every_word_must_match_the_name_the_item_or_the_start_of_the_date():
	_found, call = search("f63 2026-10")
	query, params = call.args
	assert query.count("CAST(`tabBOM`.creation AS CHAR) LIKE") == 2
	assert params["word0"] == "%f63%" and params["start0"] == "f63%"
	assert params["word1"] == "%2026-10%" and params["start1"] == "2026-10%"
	assert (params["start"], params["page_len"]) == (20, 10)


def test_a_percent_sign_or_an_underscore_in_a_word_is_matched_as_typed():
	_found, call = search("F_3")
	params = call.args[1]

	assert like("BOM-F_3-001", params["word0"]) and not like("BOM-F63-001", params["word0"])
	assert like("F_3 2026", params["start0"]) and not like("F63 2026", params["start0"])


def test_the_search_keeps_to_the_boms_the_user_may_read():
	_found, call = search("f63")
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


def test_the_permission_conditions_run_against_the_bom_table_and_keep_its_rows():
	db = sqlite3.connect(":memory:")
	db.row_factory = sqlite3.Row
	db.execute(
		"CREATE TABLE `tabBOM` (name, item, item_name, creation, docstatus, is_default, is_active, company)"
	)
	db.executemany(
		"INSERT INTO `tabBOM` VALUES (?, ?, ?, ?, 1, 1, 1, ?)",
		[
			("BOM-F63-001", "F63", "Sole F63", "2026-10-15 09:30:00", "Test Company"),
			("BOM-F80-001", "F80", "Sole F80", "2026-10-16 09:30:00", "Other Company"),
		],
	)

	def sql(query, params, as_dict):
		return [dict(row) for row in db.execute(re.sub(r"%\((\w+)\)s", r":\1", query), params)]

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_match_cond", return_value=USER_PERMISSIONS),
	):
		frappe.db.sql.side_effect = sql
		found = module.search_boms("sole", 0, 10, {"is_active": 1})
	assert found == [("BOM-F63-001", "F63 Sole F63\nBOM-F63-001 · v001 · 2026-10-15 · Default")]

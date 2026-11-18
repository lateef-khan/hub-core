# License: MIT
"""The seam is `apply_state_list`, the `after_install` and `after_migrate` hook, on a stand-in for the two tables it writes. The
expected rows come from ISO 3166-2: `US-TX` is Texas, `CA-ON` is Ontario."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.state_list import load as module

SHIPPED = Path(module.__file__).parent / "data" / "iso_3166_2.json"
SMALL = {
	"source": "https://example.test/iso-codes",
	"version": "9.9",
	"license": "LGPL-2.1-or-later",
	"subdivisions": [["US-TX", "Texas"], ["US-NY", "New York"], ["CA-ON", "Ontario"]],
}


class Tables:
	"""`Code List` and `Common Code` as `frappe.db` and `frappe.get_doc` read and write them."""

	def __init__(self):
		self.code_lists = {}
		self.common_codes = []

	def exists(self, doctype, name):
		assert doctype == "Code List"
		return name in self.code_lists

	def get_all(self, doctype, filters=None, pluck=None):
		assert doctype == "Common Code"
		rows = [row for row in self.common_codes if row["code_list"] == filters["code_list"]]
		return [row[pluck] for row in rows]

	def bulk_insert(self, doctype, fields, values, ignore_duplicates=False, chunk_size=1000):
		assert doctype == "Common Code"
		self.common_codes += [dict(zip(fields, row, strict=True)) for row in values]

	def get_doc(self, values):
		tables = self

		def insert(**_):
			tables.code_lists[values["__newname"]] = values

		return SimpleNamespace(insert=insert)


@pytest.fixture
def tables():
	tables = Tables()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "now", return_value="2026-01-01 00:00:00"),
	):
		frappe.db = tables
		frappe.get_all = tables.get_all
		frappe.get_doc = tables.get_doc
		frappe.generate_hash = mock.Mock(side_effect=lambda **_: f"h{len(tables.common_codes)}{id(object())}")
		yield tables


def codes(tables):
	return {row["common_code"]: row["title"] for row in tables.common_codes}


def test_a_site_with_no_list_gets_the_code_list_and_a_row_for_each_subdivision(tables):
	module.apply_state_list(SMALL)

	assert codes(tables) == {"US-TX": "Texas", "US-NY": "New York", "CA-ON": "Ontario"}
	assert tables.code_lists["ISO 3166-2"]["version"] == "9.9"


def test_a_second_run_adds_nothing(tables):
	module.apply_state_list(SMALL)
	module.apply_state_list(SMALL)

	assert len(tables.common_codes) == 3


def test_a_row_a_person_edited_is_kept_as_edited(tables):
	module.apply_state_list(SMALL)
	texas = next(row for row in tables.common_codes if row["common_code"] == "US-TX")
	texas["title"] = "Texas (Lone Star)"

	module.apply_state_list(SMALL)

	assert codes(tables)["US-TX"] == "Texas (Lone Star)"
	assert len(tables.common_codes) == 3


def test_a_row_that_is_new_in_the_file_is_added_and_the_old_code_list_is_not_rewritten(tables):
	module.apply_state_list(SMALL)
	newer = {**SMALL, "version": "10.0", "subdivisions": [*SMALL["subdivisions"], ["US-WA", "Washington"]]}

	module.apply_state_list(newer)

	assert codes(tables)["US-WA"] == "Washington"
	assert tables.code_lists["ISO 3166-2"]["version"] == "9.9"


def test_the_shipped_file_has_the_states_the_spec_names_and_no_code_twice():
	rows = json.loads(SHIPPED.read_text(encoding="utf-8"))["subdivisions"]
	by_code = dict(rows)

	assert by_code["US-TX"] == "Texas"
	assert by_code["CA-ON"] == "Ontario"
	assert by_code["DE-BY"] == "Bayern"
	assert len(by_code) == len(rows)

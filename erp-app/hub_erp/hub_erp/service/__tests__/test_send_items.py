# License: MIT

import json
from unittest import mock

import pytest

from hub_erp.service import send_items as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.parse_json.side_effect = json.loads
		frappe.throw.side_effect = RuntimeError
		yield frappe


def test_the_picked_lines_are_the_item_code_and_the_quantity_of_each(site):
	items = json.dumps(
		[{"item_code": "P-BELT", "qty": 2, "item_name": "Running belt T85", "stock_uom": "Nos"}]
	)
	assert module._lines(items) == [{"item_code": "P-BELT", "qty": 2}]


def test_a_list_that_arrives_already_parsed_is_read_the_same(site):
	site.parse_json.side_effect = lambda value: value
	assert module._lines([{"item_code": "P-BELT", "qty": "3"}]) == [{"item_code": "P-BELT", "qty": "3"}]


def test_no_picked_item_is_refused(site):
	with pytest.raises(RuntimeError):
		module._lines("[]")


@pytest.mark.parametrize("qty", [0, -1, None, "0"])
def test_a_quantity_that_is_not_more_than_0_is_refused(site, qty):
	with pytest.raises(RuntimeError):
		module._lines(json.dumps([{"item_code": "P-BELT", "qty": qty}]))


@pytest.fixture
def covered_today():
	with mock.patch.object(module, "coverage") as coverage:
		coverage.resolve.return_value.parts_covered = True
		yield coverage


def test_the_claim_forms_parts_covered_is_the_quotes(site, covered_today):
	assert module._parts_covered("SN-1", None, "0") == 0
	covered_today.resolve.assert_not_called()


def test_a_case_with_an_open_claim_quotes_the_claims_parts_covered_not_todays_coverage(site, covered_today):
	site.db.get_value.return_value = 0
	with mock.patch.object(module.claims, "open_claim_of", return_value="SER-WRN-1"):
		assert module._parts_covered("SN-1", "ISS-1", None) == 0
	site.db.get_value.assert_called_once_with("Warranty Claim", "SER-WRN-1", "parts_covered")


def test_a_case_with_no_open_claim_quotes_what_the_coverage_says_today(site, covered_today):
	with mock.patch.object(module.claims, "open_claim_of", return_value=None):
		assert module._parts_covered("SN-1", "ISS-1", None) == 1
	covered_today.resolve.assert_called_once_with("SN-1")

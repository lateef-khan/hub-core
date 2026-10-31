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


def test_the_claim_forms_day_is_the_quotes(site):
	with mock.patch.object(module.claims, "open_claim_of") as open_claim_of:
		assert module._quote_day("ISS-1", "2026-03-01") == "2026-03-01"
	open_claim_of.assert_not_called()


def test_a_case_with_an_open_claim_quotes_on_the_claims_issue_date(site):
	site.db.get_value.return_value = "2026-03-01"
	with mock.patch.object(module.claims, "open_claim_of", return_value="SER-WRN-1"):
		assert module._quote_day("ISS-1", None) == "2026-03-01"
	site.db.get_value.assert_called_once_with("Warranty Claim", "SER-WRN-1", "complaint_date")


def test_a_case_with_no_open_claim_quotes_on_today(site):
	with mock.patch.object(module.claims, "open_claim_of", return_value=None):
		assert module._quote_day("ISS-1", None) is None

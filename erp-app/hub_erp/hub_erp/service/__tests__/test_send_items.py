# License: MIT

import json
from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import send_items as module
from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.coverage_answer import CoverageAnswer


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


class Claim(SimpleNamespace):
	def append(self, field, values):
		getattr(self, field).append(values)


def test_a_motor_part_is_covered_by_the_motor_while_a_belt_follows_parts_covered(site, covered_today):
	covered_today.resolve.return_value = CoverageAnswer(
		parts_covered_until=date(2026, 1, 1),
		labor_covered_until=None,
		parts_covered=False,
		labor_covered=False,
		coverages=("WC-7",),
		components=(ComponentAnswer(component="Motor", covered_until=None, covered=True, lifetime=True),),
	)
	site.get_cached_value.side_effect = lambda doctype, name, field: {"P-MOTOR": "Motor"}.get(name)
	claim = Claim(serial_no="SN-1", parts_covered=0, parts=[])
	module._add_lines(
		claim, [{"item_code": "P-MOTOR", "qty": 1}, {"item_code": "P-BELT", "qty": 1}], "2026-10-21"
	)
	assert [(row["item_code"], row["warranty_component"], row["covered"]) for row in claim.parts] == [
		("P-MOTOR", "Motor", 1),
		("P-BELT", None, 0),
	]
	covered_today.resolve.assert_called_once_with("SN-1", "2026-10-21")


def test_a_claim_with_no_unit_covers_its_lines_as_its_parts_covered(site, covered_today):
	site.get_cached_value.return_value = "Motor"
	claim = Claim(serial_no=None, parts_covered=1, parts=[])
	module._add_lines(claim, [{"item_code": "P-MOTOR", "qty": 1}], None)
	assert claim.parts[0]["covered"] == 1
	covered_today.resolve.assert_not_called()

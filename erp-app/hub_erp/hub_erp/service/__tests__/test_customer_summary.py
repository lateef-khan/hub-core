# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import customer_summary as module
from hub_erp.service.coverage import component_rows
from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.coverage_answer import CoverageAnswer


def part(component, until=None, covered=False, lifetime=False):
	return ComponentAnswer(component=component, covered_until=until, covered=covered, lifetime=lifetime)


def answer(*components):
	return CoverageAnswer(coverages=(), components=tuple(components))


UNITS = [
	SimpleNamespace(
		name="F85-JA-0001",
		item_code="F85",
		item_name="F85 Treadmill",
		installed_at="Jane-Home",
		installation_date=date(2026, 7, 26),
	),
	SimpleNamespace(
		name="E35-JA-0007",
		item_code="E35",
		item_name="E35 Elliptical",
		installed_at=None,
		installation_date=None,
	),
]
OPEN_ISSUE = {
	"name": "ISS-1",
	"subject": "Belt slips",
	"status": "Open",
	"serial_no": "F85-JA-0001",
	"opening_date": date(2026, 10, 21),
	"modified": "2026-10-21 10:00:00",
}
CLOSED_ISSUE = {**OPEN_ISSUE, "name": "ISS-0", "status": "Closed", "serial_no": "E35-JA-0007"}
CLAIM = {"name": "WC-1", "status": "Open", "serial_no": "F85-JA-0001", "issue": "ISS-1"}
RMA = {"name": "RMA-2026-00001", "status": "Draft", "issue": None}
VISIT = {
	"name": "TASK-1",
	"subject": "Service visit WC-1",
	"status": "Open",
	"exp_start_date": "2026-10-22 09:00:00",
	"serial_no": "F85-JA-0001",
	"warranty_claim": "WC-1",
}


def customer_row(**values):
	return SimpleNamespace(
		**{
			"customer_name": "Jane Alvarez",
			"mobile_no": "+1 512 555 0142",
			"email_id": "jane.alvarez@example.com",
			"primary_address": "12 Barton Springs, Austin TX",
			"territory": "Texas",
			"customer_primary_contact": "Jane Alvarez-Jane Alvarez",
			"customer_primary_address": "Jane Alvarez-Shipping",
			**values,
		}
	)


@pytest.fixture
def site():
	"""A site where the caller may read everything; a test names the DocTypes it may not in `site.denied`."""
	denied = set()
	rows = {"Serial No": UNITS, "Warranty Claim": [CLAIM], "RMA": [RMA], "Task": [VISIT]}

	def get_list(doctype, filters=None, **kwargs):
		if doctype == "Issue":
			return [dict(CLOSED_ISSUE)] if filters["status"][0] == "in" else [dict(OPEN_ISSUE)]
		return [dict(row) if isinstance(row, dict) else row for row in rows[doctype]]

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "coverage") as coverage,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.db.exists.return_value = True
		frappe.db.get_value.return_value = customer_row()
		frappe.has_permission.side_effect = lambda doctype, ptype="read", doc=None: doctype not in denied
		frappe.get_list.side_effect = get_list
		frappe.throw.side_effect = RuntimeError
		coverage.component_rows.side_effect = component_rows
		coverage.resolve_many.return_value = {
			"F85-JA-0001": answer(
				part("Frame", covered=True, lifetime=True),
				part("Motor", date(2028, 7, 22), covered=True),
				part("Deck", date(2027, 7, 23), covered=True),
			),
			"E35-JA-0007": answer(part("Motor", date(2026, 1, 1))),
		}
		yield SimpleNamespace(frappe=frappe, coverage=coverage, denied=denied)


def test_the_customer_block_has_the_contact_as_erpnext_keeps_it(site):
	assert module.get("Jane Alvarez")["customer"] == {
		"name": "Jane Alvarez",
		"customer_name": "Jane Alvarez",
		"phone": "+1 512 555 0142",
		"email": "jane.alvarez@example.com",
		"address": "12 Barton Springs, Austin TX",
		"territory": "Texas",
	}


def asked_for(frappe_mock, answers):
	"""`frappe.db.get_value` answers by DocType, as the database would."""
	frappe_mock.db.get_value.side_effect = lambda doctype, name, fields, as_dict=False: answers.get(doctype)


def test_a_customer_with_no_copies_of_its_own_gets_the_phone_email_and_address_of_its_primary_ones(site):
	asked_for(
		site.frappe,
		{
			"Customer": customer_row(mobile_no=None, email_id=None, primary_address=None),
			"Contact": SimpleNamespace(
				mobile_no=None, phone="+1 512 555 0142", email_id="jane.alvarez@example.com"
			),
			"Address": SimpleNamespace(
				address_line1="418 Barton Springs Rd",
				address_line2=None,
				city="Austin",
				state="TX",
				pincode="78704",
			),
		},
	)
	customer = module.get("Jane Alvarez")["customer"]
	assert (customer["phone"], customer["email"]) == ("+1 512 555 0142", "jane.alvarez@example.com")
	assert customer["address"] == "418 Barton Springs Rd, Austin, TX 78704"


def test_the_contact_and_address_are_not_read_when_the_customer_has_the_copies(site):
	module.get("Jane Alvarez")
	assert [call.args[0] for call in site.frappe.db.get_value.call_args_list] == ["Customer"]


def test_the_contact_and_address_are_left_out_for_a_caller_who_may_not_read_them(site):
	site.denied.update({"Contact", "Address"})
	asked_for(site.frappe, {"Customer": customer_row(mobile_no=None, email_id=None, primary_address=None)})
	customer = module.get("Jane Alvarez")["customer"]
	assert (customer["phone"], customer["email"], customer["address"]) == (None, None, None)


def test_each_unit_has_its_coverage_from_the_one_rule_asked_once_for_all_units(site):
	units = module.get("Jane Alvarez")["units"]
	site.coverage.resolve_many.assert_called_once_with(["F85-JA-0001", "E35-JA-0007"])
	assert units[0] == {
		"serial_no": "F85-JA-0001",
		"item_code": "F85",
		"item_name": "F85 Treadmill",
		"installed_at": "Jane-Home",
		"installation_date": date(2026, 7, 26),
		"components": [
			{"component": "Frame", "covered_until": None, "covered": 1, "lifetime": 1},
			{"component": "Motor", "covered_until": "2028-07-22", "covered": 1, "lifetime": 0},
			{"component": "Deck", "covered_until": "2027-07-23", "covered": 1, "lifetime": 0},
		],
	}
	assert units[1]["components"] == [
		{"component": "Motor", "covered_until": "2026-01-01", "covered": 0, "lifetime": 0}
	]


def test_the_units_are_the_ones_that_belong_to_the_customer(site):
	module.get("Jane Alvarez")
	unit_calls = [call for call in site.frappe.get_list.call_args_list if call.args[0] == "Serial No"]
	assert [call.kwargs["filters"] for call in unit_calls] == [{"customer": "Jane Alvarez"}]


def test_the_open_issues_come_first_then_the_latest_finished_ones(site):
	issues = module.get("Jane Alvarez")["issues"]
	assert [(issue["name"], issue["status"], issue["open"]) for issue in issues] == [
		("ISS-1", "Open", True),
		("ISS-0", "Closed", False),
	]


def test_the_open_claims_returns_and_visits_are_listed(site):
	summary = module.get("Jane Alvarez")
	assert [claim["name"] for claim in summary["claims"]] == ["WC-1"]
	assert [rma["name"] for rma in summary["rmas"]] == ["RMA-2026-00001"]
	assert [(visit["name"], visit["warranty_claim"]) for visit in summary["visits"]] == [("TASK-1", "WC-1")]
	assert summary["hidden"] == []


def test_a_part_the_caller_may_not_read_is_empty_and_named_in_hidden(site):
	site.denied.update({"Serial No", "RMA"})
	summary = module.get("Jane Alvarez")
	assert (summary["units"], summary["rmas"]) == ([], [])
	assert summary["hidden"] == ["Serial No", "RMA"]
	assert [issue["name"] for issue in summary["issues"]] == ["ISS-1", "ISS-0"]
	site.coverage.resolve_many.assert_not_called()


def test_a_caller_who_may_not_read_the_customer_gets_the_name_only(site):
	site.denied.add("Customer")
	summary = module.get("Jane Alvarez")
	assert summary["customer"] == {"name": "Jane Alvarez"}
	assert summary["hidden"] == ["Customer"]
	site.frappe.db.get_value.assert_not_called()


def test_a_customer_that_does_not_exist_is_refused(site):
	site.frappe.db.exists.return_value = False
	with pytest.raises(RuntimeError):
		module.get("Nobody")


def test_a_caller_who_reads_none_of_the_customers_records_is_refused_and_learns_nothing(site):
	site.denied.update({"Customer", "Issue", "Warranty Claim", "Serial No"})
	with pytest.raises(RuntimeError):
		module.get("Jane Alvarez")
	site.frappe.db.exists.assert_not_called()


def test_the_address_erpnext_keeps_with_line_breaks_reads_as_one_line(site):
	site.frappe.db.get_value.return_value = customer_row(
		primary_address="418 Barton Springs Rd<br>Austin, TX 78704<br>United States<br>"
	)
	assert (
		module.get("Jane Alvarez")["customer"]["address"]
		== "418 Barton Springs Rd, Austin, TX 78704, United States"
	)

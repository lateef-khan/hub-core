# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import coverage as module

TODAY = date(2026, 10, 20)


def coverage_row(
	name,
	docstatus=1,
	start=date(2026, 1, 1),
	parts=date(2027, 1, 1),
	labor=None,
	customer="Acme",
	coverage_item="TREADMILL",
	source_detail=None,
	use=None,
):
	return SimpleNamespace(
		name=name,
		docstatus=docstatus,
		serial_no="SN-1",
		coverage_item=coverage_item,
		use=use,
		source_doctype="Sales Invoice",
		source_name="SINV-1",
		source_detail=source_detail,
		customer=customer,
		start_date=start,
		# Its Components rows named Parts and Labor (`ends`).
		parts=parts,
		labor=labor,
	)


class Serial(dict):
	__getattr__ = dict.get


def component(parent, name, end=None, lifetime=0):
	return SimpleNamespace(parent=parent, component=name, end_date=end, lifetime=lifetime)


def ends(rows):
	"""The Components rows named Parts and Labor of each coverage row."""
	return [
		component(row.name, name, end)
		for row in rows
		for name, end in (("Parts", row.parts), ("Labor", row.labor))
		if end
	]


def serial(**values):
	return Serial(
		name="SN-1",
		warehouse=None,
		warranty_expiry_date=None,
		amc_expiry_date=None,
		maintenance_status=None,
		customer=None,
		**values,
	)


@pytest.fixture
def site():
	site = mock.Mock(rows=[], components=[], serial=serial(), written={})

	def get_all(doctype, filters=None, pluck=None, **_):
		if doctype == module.COMPONENT:
			parts = ends(site.rows) + site.components
			return [part for part in parts if part.parent in filters["parent"][1]]
		assert doctype == module.WARRANTY_COVERAGE
		wanted = (
			filters["docstatus"][1] if isinstance(filters["docstatus"], tuple) else (filters["docstatus"],)
		)
		rows = [
			row
			for row in site.rows
			if row.docstatus in wanted
			and all(getattr(row, field) == value for field, value in filters.items() if field != "docstatus")
		]
		return [getattr(row, pluck) for row in rows] if pluck else rows

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "nowdate", return_value=str(TODAY)),
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))),
		mock.patch.object(
			module, "_maintenance_status", side_effect=lambda warranty, amc: f"status:{warranty}"
		),
	):
		frappe.get_all.side_effect = get_all
		frappe.db.get_value.side_effect = lambda *_a, **_k: site.serial
		frappe.db.set_value.side_effect = lambda doctype, name, field, value=None, **_k: site.written.update(
			field if isinstance(field, dict) else {field: value}
		)
		site.frappe = frappe
		yield site


def test_a_unit_with_no_coverage_is_left_as_erpnext_has_it(site):
	assert module.restamp("SN-1") is False
	site.frappe.db.set_value.assert_not_called()


def test_a_submitted_coverage_is_copied_to_the_serial_no(site):
	site.rows = [coverage_row("WC-1", labor=date(2026, 4, 1))]
	assert module.restamp("SN-1") is True
	assert site.written == {
		"warranty_expiry_date": date(2027, 1, 1),
		"maintenance_status": "status:2027-01-01",
		"customer": "Acme",
	}


def test_a_second_restamp_writes_nothing(site):
	site.rows = [coverage_row("WC-1")]
	site.serial = serial()
	site.serial.update(
		warranty_expiry_date=date(2027, 1, 1), maintenance_status="status:2027-01-01", customer="Acme"
	)
	assert module.restamp("SN-1") is False


def test_a_unit_whose_coverage_is_all_void_has_no_date(site):
	site.rows = [coverage_row("WC-1", docstatus=2)]
	site.serial = serial()
	site.serial.update(warranty_expiry_date=date(2027, 1, 1), maintenance_status="Under Warranty")
	assert module.restamp("SN-1") is True
	assert site.written == {"warranty_expiry_date": None, "maintenance_status": "status:None"}


def test_a_unit_in_stock_with_no_coverage_left_has_no_customer(site):
	site.rows = [coverage_row("WC-1", docstatus=2)]
	site.serial = serial()
	site.serial.update(warehouse="Stores", customer="Acme")
	module.restamp("SN-1")
	assert site.written["customer"] is None


def test_resolve_counts_only_submitted_coverage(site):
	site.rows = [coverage_row("WC-1"), coverage_row("WC-2", docstatus=2, parts=date(2030, 1, 1))]
	answer = module.resolve("SN-1", "2026-06-01")
	assert [(part.component, part.covered_until) for part in answer.components] == [
		("Parts", date(2027, 1, 1))
	]
	assert answer.coverages == ("WC-1",)


def test_void_gives_the_reason_and_cancels(site):
	coverage = site.frappe.get_doc.return_value
	module.void("WC-1", "Returned")
	assert coverage.void_reason == "Returned"
	coverage.cancel.assert_called_once_with()


def test_a_replacement_keeps_the_old_end_dates(site):
	site.rows = [coverage_row("WC-1", parts=date(2027, 1, 1), labor=date(2026, 4, 1))]
	with (
		mock.patch.object(module, "register", return_value="WC-9") as register,
		mock.patch.object(module, "void") as void,
	):
		assert module.move("SN-1", "SN-2", "Replaced by RMA-1", "RMA", "RMA-1") == ["WC-9"]
	register.assert_called_once_with(
		coverage_item="TREADMILL",
		start_date=date(2026, 1, 1),
		serial_no="SN-2",
		customer="Acme",
		source_doctype="RMA",
		source_name="RMA-1",
		use=None,
		components=ends(site.rows),
	)
	assert void.call_args.args[0] == "WC-1"


def test_a_replacement_keeps_the_old_use_and_every_component(site):
	site.rows = [coverage_row("WC-1", use="Home", parts=None)]
	site.components = [
		component("WC-1", "Parts", date(2027, 1, 1)),
		component("WC-1", "Frame", lifetime=1),
	]
	with (
		mock.patch.object(module, "register", return_value="WC-9") as register,
		mock.patch.object(module, "void"),
	):
		module.move("SN-1", "SN-2", "Replaced")
	kwargs = register.call_args.kwargs
	assert kwargs["use"] == "Home"
	assert [(row.component, row.end_date, row.lifetime) for row in kwargs["components"]] == [
		("Parts", date(2027, 1, 1), 0),
		("Frame", None, 1),
	]


def deleted(site):
	return [call.args[1] for call in site.frappe.delete_doc.call_args_list]


def test_cancelling_a_document_deletes_its_drafts_and_voids_the_submitted(site):
	site.rows = [coverage_row("WC-1"), coverage_row("WC-2", docstatus=0)]
	with mock.patch.object(module, "void") as void:
		assert module.void_by_source("Sales Invoice", "SINV-1", "Cancelled") == ["WC-1"]
	assert deleted(site) == ["WC-2"]
	void.assert_called_once_with("WC-1", "Cancelled")


def plans_on_one_invoice():
	return [
		coverage_row("WC-1", coverage_item="PLAN-2Y", source_detail="SII-1"),
		coverage_row("WC-2", coverage_item="PLAN-2Y", source_detail="SII-2"),
		coverage_row("WC-3", docstatus=0, coverage_item="PLAN-2Y", source_detail="SII-3"),
		coverage_row("WC-4", docstatus=0, coverage_item="PLAN-2Y", source_detail="SII-4"),
		coverage_row("WC-5", coverage_item="TREADMILL", source_detail="SII-5"),
	]


def test_a_refunded_plan_line_deletes_only_its_own_draft(site):
	site.rows = plans_on_one_invoice()
	with mock.patch.object(module, "void") as void:
		assert module.void_by_source("Sales Invoice", "SINV-1", "Refunded", "PLAN-2Y", "SII-3") == []
	assert deleted(site) == ["WC-3"]
	void.assert_not_called()


def test_a_refunded_plan_line_voids_only_its_own_coverage(site):
	site.rows = plans_on_one_invoice()
	with mock.patch.object(module, "void") as void:
		assert module.void_by_source("Sales Invoice", "SINV-1", "Refunded", "PLAN-2Y", "SII-1") == ["WC-1"]
	assert deleted(site) == []
	void.assert_called_once_with("WC-1", "Refunded")


def test_a_credit_row_with_no_invoice_line_refunds_every_plan_of_that_item(site):
	site.rows = plans_on_one_invoice()
	with mock.patch.object(module, "void") as void:
		assert module.void_by_source("Sales Invoice", "SINV-1", "Refunded", "PLAN-2Y", None) == [
			"WC-1",
			"WC-2",
		]
	assert deleted(site) == ["WC-3", "WC-4"]
	assert [call.args[0] for call in void.call_args_list] == ["WC-1", "WC-2"]


def test_the_daily_job_ends_old_coverage_and_restamps_the_unit(site):
	rows = [coverage_row("WC-1", parts=date(2026, 10, 19))]
	site.frappe.get_all.side_effect = lambda doctype, **kwargs: {
		module.WARRANTY_COVERAGE: rows if kwargs.get("fields") else [],
		module.COMPONENT: ends(rows),
		module.SERIAL_NO: [serial()],
	}[doctype]
	assert module.restamp_all() == 1
	assert site.written["status"] == "Expired"
	assert site.written["warranty_expiry_date"] == date(2026, 10, 19)


def test_the_daily_job_does_not_end_a_coverage_that_still_covers_a_component(site):
	rows = [coverage_row("WC-1", parts=date(2026, 10, 19)), coverage_row("WC-2", parts=date(2026, 10, 19))]
	parts = [component("WC-1", "Frame", lifetime=1), component("WC-2", "Deck", date(2036, 10, 19))]
	site.frappe.get_all.side_effect = lambda doctype, **kwargs: {
		module.WARRANTY_COVERAGE: rows if kwargs.get("fields") else [],
		module.COMPONENT: ends(rows) + parts,
		module.SERIAL_NO: [],
	}[doctype]
	module.restamp_all()
	assert "status" not in site.written


def test_resolve_answers_each_component_of_the_coverage(site):
	site.rows = [coverage_row("WC-1", labor=date(2026, 4, 1))]
	site.components = [component("WC-1", "Motor", lifetime=1)]
	answer = module.resolve("SN-1", "2026-06-01")
	assert [(part.component, part.covered, part.lifetime) for part in answer.components] == [
		("Parts", True, False),
		("Labor", False, False),
		("Motor", True, True),
	]


def test_resolve_many_answers_each_unit_in_two_queries_and_a_unit_with_no_coverage_is_uncovered(site):
	other = coverage_row("WC-2", parts=date(2027, 6, 1))
	other.serial_no = "SN-2"
	rows = [coverage_row("WC-1"), other]
	site.frappe.get_all.side_effect = lambda doctype, **_k: (
		rows if doctype == module.WARRANTY_COVERAGE else ends(rows)
	)
	answers = module.resolve_many(["SN-1", "SN-2", "SN-3"])
	assert {
		sn: [(part.component, part.covered_until) for part in answer.components]
		for sn, answer in answers.items()
	} == {
		"SN-1": [("Parts", date(2027, 1, 1))],
		"SN-2": [("Parts", date(2027, 6, 1))],
		"SN-3": [],
	}
	assert answers["SN-3"].any_covered is False
	assert site.frappe.get_all.call_count == 2


def test_transfer_makes_each_coverage_again_for_the_new_owner_with_the_same_dates_and_source(site):
	site.rows = [
		coverage_row("WC-1", labor=date(2026, 4, 1), source_detail="DNI-1"),
		coverage_row("WC-2", start=date(2026, 3, 1), parts=date(2029, 3, 1), coverage_item="PLAN-3Y"),
	]
	with (
		mock.patch.object(module, "register", side_effect=["WC-3", "WC-4"]) as register,
		mock.patch.object(module, "void"),
	):
		assert module.transfer("SN-1", "Ken Wu", "Sold on") == ["WC-3", "WC-4"]
	assert [call.kwargs for call in register.call_args_list] == [
		{
			"coverage_item": "TREADMILL",
			"start_date": date(2026, 1, 1),
			"serial_no": "SN-1",
			"customer": "Ken Wu",
			"source_doctype": "Sales Invoice",
			"source_name": "SINV-1",
			"source_detail": "DNI-1",
			"use": None,
			"components": [
				component("WC-1", "Parts", date(2027, 1, 1)),
				component("WC-1", "Labor", date(2026, 4, 1)),
			],
		},
		{
			"coverage_item": "PLAN-3Y",
			"start_date": date(2026, 3, 1),
			"serial_no": "SN-1",
			"customer": "Ken Wu",
			"source_doctype": "Sales Invoice",
			"source_name": "SINV-1",
			"source_detail": None,
			"use": None,
			"components": [component("WC-2", "Parts", date(2029, 3, 1))],
		},
	]


def test_transfer_voids_the_old_coverage_with_the_reason(site):
	site.rows = [coverage_row("WC-1")]
	with (
		mock.patch.object(module, "register", return_value="WC-2"),
		mock.patch.object(module, "void") as void,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		module.transfer("SN-1", "Ken Wu", "Sold on")
	void.assert_called_once_with("WC-1", "Transferred to Ken Wu: Sold on")


def test_transfer_leaves_a_void_coverage_void(site):
	site.rows = [coverage_row("WC-1", docstatus=2)]
	with mock.patch.object(module, "register") as register, mock.patch.object(module, "void") as void:
		assert module.transfer("SN-1", "Ken Wu", "Sold on") == []
	register.assert_not_called()
	void.assert_not_called()


def test_the_view_of_a_unit_is_its_status_and_a_row_per_component_the_covered_ones_first(site):
	site.rows = [coverage_row("WC-1", labor=date(2026, 4, 1))]
	site.components = [component("WC-1", "Motor", lifetime=1)]
	assert module.view(module.resolve("SN-1", "2026-06-01")) == {
		"status": "partly",
		"covered": 2,
		"total": 3,
		"rows": [
			{
				"component": "Parts",
				"covered_until": "2027-01-01",
				"covered": 1,
				"lifetime": 0,
				"days_left": 74,
			},
			{"component": "Motor", "covered_until": None, "covered": 1, "lifetime": 1, "days_left": None},
			{
				"component": "Labor",
				"covered_until": "2026-04-01",
				"covered": 0,
				"lifetime": 0,
				"days_left": None,
			},
		],
	}


# A Warranty Claim asks for its complaint date: the status is for that day, the days left count from today.
def test_days_left_count_from_today_with_the_last_day_counted_whatever_day_the_status_is_for(site):
	site.rows = [coverage_row("WC-1", parts=date(2026, 8, 1), labor=TODAY)]

	shown = module.view(module.resolve("SN-1", "2026-06-01"))

	assert shown["status"] == "covered"
	assert [(row["component"], row["covered"], row["days_left"]) for row in shown["rows"]] == [
		("Parts", 1, None),
		("Labor", 1, 1),
	]


def test_a_coverage_that_starts_on_a_day_to_come_shows_what_it_will_cover(site):
	site.frappe.get_doc.return_value = SimpleNamespace(
		name="WC-1",
		docstatus=0,
		start_date="2026-11-01",
		customer="Acme",
		components=[SimpleNamespace(component="Parts", end_date="2027-11-01", lifetime=0)],
		check_permission=mock.Mock(),
	)
	assert module.coverage_view("WC-1") == {
		"status": "covered",
		"covered": 1,
		"total": 1,
		"rows": [
			{
				"component": "Parts",
				"covered_until": "2027-11-01",
				"covered": 1,
				"lifetime": 0,
				"days_left": 378,
			}
		],
	}
	site.frappe.get_doc.return_value.check_permission.assert_called_once_with("read")


def test_a_voided_coverage_shows_as_not_covered(site):
	site.frappe.get_doc.return_value = SimpleNamespace(
		name="WC-1",
		docstatus=2,
		start_date="2026-01-01",
		customer="Acme",
		components=[SimpleNamespace(component="Parts", end_date="2030-01-01", lifetime=0)],
		check_permission=mock.Mock(),
	)
	assert module.coverage_view("WC-1") == {"status": "none", "covered": 0, "total": 0, "rows": []}
	site.frappe.get_doc.return_value.check_permission.assert_called_once_with("read")


def test_the_component_rows_of_an_answer_are_the_browsers_rows_in_the_order_given(site):
	site.rows = [coverage_row("WC-1", parts=None)]
	site.components = [
		component("WC-1", None, date(2027, 1, 1)),
		component("WC-1", "Motor", lifetime=1),
	]
	with mock.patch.object(module, "_", side_effect=lambda text: text):
		rows = module.component_rows(module.resolve("SN-1", "2026-06-01").components)
	assert rows == [
		{"component": "Whole unit", "covered_until": "2027-01-01", "covered": 1, "lifetime": 0},
		{"component": "Motor", "covered_until": None, "covered": 1, "lifetime": 1},
	]

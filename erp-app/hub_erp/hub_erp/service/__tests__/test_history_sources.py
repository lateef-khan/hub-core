# License: MIT

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import history_sources as module


class Row(dict):
	__getattr__ = dict.get


def with_rows(site):
	def put(rows):
		for row in rows:
			row.components = site.rows.get("Warranty Coverage Component", {}).get(row.name, [])
		return rows

	return put


@pytest.fixture
def site():
	site = mock.Mock(readable=True, rows={}, meta_has_serial=True)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "strip_html", side_effect=lambda text: text),
		mock.patch.object(module, "cstr", side_effect=lambda value: value or ""),
		mock.patch.object(module, "with_components", side_effect=with_rows(site)),
	):
		frappe.has_permission.side_effect = lambda *_a, **_k: site.readable
		frappe.get_all.side_effect = lambda doctype, **_k: site.rows.get(doctype, [])
		frappe.get_list.side_effect = lambda doctype, **_k: site.rows.get(doctype, [])
		frappe.get_meta.return_value.has_field.side_effect = lambda field: site.meta_has_serial
		frappe.format.side_effect = lambda value, _type: value.isoformat()
		site.frappe = frappe
		yield site


def test_shorten_makes_one_line_and_cuts_a_long_text_with_an_ellipsis():
	with (
		mock.patch.object(module, "strip_html", side_effect=lambda text: text),
		mock.patch.object(module, "cstr", side_effect=lambda value: value or ""),
	):
		assert module.shorten("belt\n  slips   badly") == "belt slips badly"
		assert module.shorten("abcdefgh", length=5) == "abcd…"
		assert module.shorten(None) == ""


def test_a_stock_movement_in_is_stock_in_and_out_is_stock_out(site):
	site.rows["Serial and Batch Entry"] = [
		Row(voucher_type="Purchase Receipt", voucher_no="PR-1", type_of_transaction="Inward",
			posting_datetime=datetime(2026, 1, 5, 8, 0), warehouse="Stores"),
		Row(voucher_type="Delivery Note", voucher_no="DN-1", type_of_transaction="Outward",
			posting_datetime=datetime(2026, 2, 1, 10, 0), warehouse="Stores"),
	]  # fmt: skip
	events = module.stock_moves("SN-1")
	assert [(e.kind, e.doctype, e.name, e.detail) for e in events] == [
		("Stock In", "Purchase Receipt", "PR-1", "Stores"),
		("Stock Out", "Delivery Note", "DN-1", "Stores"),
	]


def test_a_stock_movement_of_a_document_the_user_may_not_read_is_left_out(site):
	site.readable = False
	site.rows["Serial and Batch Entry"] = [
		Row(voucher_type="Delivery Note", voucher_no="DN-1", type_of_transaction="Outward",
			posting_datetime=datetime(2026, 2, 1, 10, 0), warehouse="Stores"),
	]  # fmt: skip
	assert module.stock_moves("SN-1") == []


def test_the_installation_of_a_unit_links_to_its_note(site):
	site.frappe.db.get_value.return_value = SimpleNamespace(
		installation_date=date(2026, 2, 3), installation_note="MAT-INS-1", installed_at="Acme - Billing"
	)
	[event] = module.installation("SN-1")
	assert (event.when, event.kind, event.doctype, event.name, event.detail) == (
		date(2026, 2, 3),
		"Installed",
		"Installation Note",
		"MAT-INS-1",
		"Acme - Billing",
	)


def test_an_installation_typed_by_hand_has_no_document(site):
	site.frappe.db.get_value.return_value = SimpleNamespace(
		installation_date=date(2026, 2, 3), installation_note=None, installed_at=None
	)
	[event] = module.installation("SN-1")
	assert (event.doctype, event.name) == (None, None)


def test_a_unit_that_was_never_installed_has_no_installation_event(site):
	site.frappe.db.get_value.return_value = SimpleNamespace(
		installation_date=None, installation_note=None, installed_at=None
	)
	assert module.installation("SN-1") == []


def test_a_coverage_event_says_when_each_component_ends(site):
	site.rows["Warranty Coverage"] = [
		Row(name="WC-1", coverage_item="TREADMILL", start_date=date(2026, 2, 1), status="Active"),
	]  # fmt: skip
	site.rows["Warranty Coverage Component"] = {
		"WC-1": [
			Row(component="Motor", end_date=date(2027, 2, 1), lifetime=0),
			Row(component="Deck", end_date=None, lifetime=0),
		]
	}
	[event] = module.coverage("SN-1")
	assert (event.when, event.name, event.status) == (date(2026, 2, 1), "WC-1", "Active")
	assert event.detail == "TREADMILL: Motor until 2027-02-01, Deck until none"


def test_a_coverage_event_says_which_components_it_covers_for_life_in_the_order_listed(site):
	site.rows["Warranty Coverage"] = [
		Row(name="WC-2", coverage_item="TREADMILL", start_date=date(2026, 5, 1), status="Active"),
	]  # fmt: skip
	site.rows["Warranty Coverage Component"] = {
		"WC-2": [
			Row(component="Motor", end_date=None, lifetime=1),
			Row(component="Battery", end_date=date(2027, 5, 1), lifetime=0),
			Row(component="Frame", end_date=None, lifetime=1),
			Row(component="Deck", end_date=date(2034, 5, 1), lifetime=0),
		]
	}
	[event] = module.coverage("SN-1")
	assert event.detail == (
		"TREADMILL: Motor: lifetime, Battery until 2027-05-01, Frame: lifetime, Deck until 2034-05-01"
	)


def test_a_coverage_event_names_the_whole_unit_when_the_coverage_has_no_component(site):
	site.rows["Warranty Coverage"] = [
		Row(name="WC-3", coverage_item="TREADMILL", start_date=date(2026, 2, 1), status="Active"),
	]  # fmt: skip
	site.rows["Warranty Coverage Component"] = {
		"WC-3": [Row(component=None, end_date=date(2027, 2, 1), lifetime=0)]
	}
	with mock.patch("hub_erp.service.coverage._", side_effect=lambda text: text):
		[event] = module.coverage("SN-1")
	assert event.detail == "TREADMILL: Whole unit until 2027-02-01"


def test_a_source_the_user_may_not_read_gives_nothing(site):
	site.readable = False
	site.rows["Warranty Claim"] = [
		Row(name="C-1", complaint_date=date(2026, 5, 1), status="Open", complaint="x")
	]
	assert module.warranty_claims("SN-1") == []
	assert module.coverage("SN-1") == []
	assert module.maintenance_visits("SN-1") == []
	assert module.issues("SN-1") == []
	assert module.rmas("SN-1") == []
	assert module.visits("SN-1") == []


def test_a_warranty_claim_event_carries_its_status_and_a_short_complaint(site):
	site.rows["Warranty Claim"] = [
		Row(name="SER-WRN-1", complaint_date=date(2026, 5, 1), status="Open", complaint="Belt slips"),
	]
	[event] = module.warranty_claims("SN-1")
	assert (event.when, event.kind, event.name, event.status, event.detail) == (
		date(2026, 5, 1),
		"Warranty Claim",
		"SER-WRN-1",
		"Open",
		"Belt slips",
	)


def test_a_maintenance_visit_event_shows_the_work_done_on_this_unit(site):
	site.rows["Maintenance Visit Purpose"] = [Row(parent="MAT-MVS-1", work_done="Replaced belt")]
	site.rows["Maintenance Visit"] = [
		Row(
			name="MAT-MVS-1",
			mntc_date=date(2026, 6, 2),
			status="Submitted",
			completion_status="Fully Completed",
		),
	]
	[event] = module.maintenance_visits("SN-1")
	assert (event.when, event.name, event.status, event.detail) == (
		date(2026, 6, 2),
		"MAT-MVS-1",
		"Fully Completed",
		"Replaced belt",
	)


def test_a_unit_no_visit_names_has_no_visit_events(site):
	assert module.maintenance_visits("SN-1") == []


def test_issues_are_read_only_once_the_issue_has_a_serial_no_field(site):
	site.rows["Issue"] = [Row(name="ISS-1", opening_date=date(2026, 4, 1), status="Open", subject="Squeak")]
	assert [e.name for e in module.issues("SN-1")] == ["ISS-1"]
	site.meta_has_serial = False
	assert module.issues("SN-1") == []


def test_an_rma_event_says_the_unit_came_back_or_went_out_to_replace_another(site):
	site.rows["RMA Item"] = [
		Row(parent="RMA-1", serial_no="SN-1", rma_type="Repair"),
		Row(parent="RMA-2", serial_no="SN-0", rma_type="Replace"),
	]
	site.rows["RMA"] = [
		Row(name="RMA-1", posting_date=date(2026, 3, 1), status="Completed"),
		Row(name="RMA-2", posting_date=date(2026, 7, 1), status="Authorized"),
	]
	assert [(e.when, e.kind, e.name, e.status, e.detail) for e in module.rmas("SN-1")] == [
		(date(2026, 3, 1), "RMA", "RMA-1", "Completed", "Repair"),
		(date(2026, 7, 1), "RMA", "RMA-2", "Authorized", "Replaces SN-0"),
	]


def test_a_unit_no_rma_names_has_no_rma_events(site):
	assert module.rmas("SN-1") == []
	site.frappe.get_list.assert_not_called()


def test_a_visit_event_is_on_the_day_it_was_done_else_the_day_it_was_planned(site):
	site.rows["Task"] = [
		Row(name="TASK-1", subject="Visit for SER-WRN-1", status="Completed", completion_status="Fully Completed",
			completed_on=date(2026, 6, 3), exp_start_date=date(2026, 6, 1), work_done="Replaced belt"),
		Row(name="TASK-2", subject="Yearly check", status="Open", completion_status=None,
			completed_on=None, exp_start_date=date(2026, 9, 1), work_done=None),
	]  # fmt: skip
	assert [(e.when, e.kind, e.name, e.status, e.detail) for e in module.visits("SN-1")] == [
		(date(2026, 6, 3), "Visit", "TASK-1", "Fully Completed", "Replaced belt"),
		(date(2026, 9, 1), "Visit", "TASK-2", "Open", "Yearly check"),
	]


def test_visits_are_read_only_once_the_task_has_a_serial_no_field(site):
	site.rows["Task"] = [
		Row(name="TASK-1", subject="Visit", status="Open", creation=datetime(2026, 6, 1, 9, 0))
	]
	assert [e.name for e in module.visits("SN-1")] == ["TASK-1"]
	site.meta_has_serial = False
	assert module.visits("SN-1") == []

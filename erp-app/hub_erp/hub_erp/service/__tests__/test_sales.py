# License: MIT

from datetime import date
from unittest import mock

import pytest

from hub_erp.service import sales as module
from hub_erp.service.settings import DELIVERY_DATE, INVOICE_DATE

POSTED = date(2026, 10, 20)


class Row(dict):
	"""A Frappe `_dict`: a dict whose keys are also attributes."""

	__getattr__ = dict.get


TREADMILL = Row(
	warranty_period="365",
	warranty_labor_period=None,
	is_warranty_plan=0,
	plan_parts_period=None,
	plan_labor_period=None,
)
PLAN = Row(
	warranty_period=None,
	warranty_labor_period=None,
	is_warranty_plan=1,
	plan_parts_period=730,
	plan_labor_period=None,
)
NO_WARRANTY = Row(
	warranty_period=None,
	warranty_labor_period=None,
	is_warranty_plan=0,
	plan_parts_period=None,
	plan_labor_period=None,
)
ITEMS = {"TREADMILL": TREADMILL, "PLAN-2Y": PLAN, "BELT": NO_WARRANTY}
# The serials in each bundle.
BUNDLES = {"B-1": ["SN-1", "SN-2"], "B-2": ["SN-3"], "B-DN": ["SN-4"]}


def line(item_code="TREADMILL", bundle=None, **values):
	return Row(item_code=item_code, serial_and_batch_bundle=bundle, qty=1, **values)


def document(doctype, items=(), **values):
	fields = {
		"doctype": doctype,
		"name": "DOC-1",
		"customer": "Acme",
		"posting_date": "2026-10-20",
		"is_return": 0,
		"update_stock": 0,
		"items": list(items),
		"packed_items": [],
	}
	return Row({**fields, **values})


@pytest.fixture
def site():
	site = mock.Mock(starts_on=DELIVERY_DATE, existing=False, standard={})
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "coverage") as coverage,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "warranty_starts_on", side_effect=lambda: site.starts_on),
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))),
		mock.patch.object(module, "get_serial_nos", side_effect=lambda bundle: BUNDLES.get(bundle, [])),
		mock.patch.object(module, "start_date_for", side_effect=lambda **kw: kw["default"]),
	):
		coverage.item_values.side_effect = ITEMS.__getitem__
		coverage.standard_start.side_effect = lambda serial_no: site.standard.get(serial_no)
		frappe.db.exists.side_effect = lambda *_a, **_k: site.existing
		frappe.db.get_value.return_value = Row(item_code="TREADMILL", serial_and_batch_bundle="B-DN")
		frappe.get_all.return_value = []
		site.frappe, site.coverage = frappe, coverage
		yield site


def registered(site):
	return [call.kwargs for call in site.coverage.register.call_args_list]


def test_a_delivery_makes_the_standard_coverage_of_each_serial_from_its_posting_date(site):
	module.on_delivery_note_submit(document("Delivery Note", [line(bundle="B-1")]))
	assert [(k["serial_no"], k["start_date"], k["coverage_item"]) for k in registered(site)] == [
		("SN-1", POSTED, "TREADMILL"),
		("SN-2", POSTED, "TREADMILL"),
	]
	assert registered(site)[0]["source_doctype"] == "Delivery Note"
	assert registered(site)[0]["customer"] == "Acme"


def test_an_item_with_no_warranty_period_makes_none(site):
	module.on_delivery_note_submit(document("Delivery Note", [line("BELT", bundle="B-2")]))
	site.coverage.register.assert_not_called()


def test_a_delivery_that_made_its_coverage_already_makes_it_once(site):
	site.existing = True
	module.on_delivery_note_submit(document("Delivery Note", [line(bundle="B-2")]))
	site.coverage.register.assert_not_called()


def test_with_the_invoice_date_setting_a_delivery_makes_none(site):
	site.starts_on = INVOICE_DATE
	module.on_delivery_note_submit(document("Delivery Note", [line(bundle="B-2")]))
	site.coverage.register.assert_not_called()


def test_a_return_voids_every_coverage_of_the_units_and_makes_none(site):
	module.on_delivery_note_submit(document("Delivery Note", [line(bundle="B-1")], is_return=1))
	assert [call.args[0] for call in site.coverage.void_serial.call_args_list] == ["SN-1", "SN-2"]
	site.coverage.register.assert_not_called()


def test_an_invoice_that_updates_stock_makes_the_coverage_whatever_the_setting(site):
	site.starts_on = INVOICE_DATE
	module.on_sales_invoice_submit(
		document("Sales Invoice", [line(bundle="B-2")], update_stock=1, posting_date="2026-10-25")
	)
	assert [(k["serial_no"], k["start_date"]) for k in registered(site)] == [("SN-3", date(2026, 10, 25))]


def test_with_the_invoice_date_setting_an_invoice_starts_the_coverage_of_its_delivery_note_serials(site):
	site.starts_on = INVOICE_DATE
	invoice = document("Sales Invoice", [line(dn_detail="DNI-1")], posting_date="2026-11-02")
	module.on_sales_invoice_submit(invoice)
	assert [(k["serial_no"], k["start_date"]) for k in registered(site)] == [("SN-4", date(2026, 11, 2))]


def test_with_the_delivery_date_setting_an_invoice_that_moves_no_stock_makes_none(site):
	module.on_sales_invoice_submit(document("Sales Invoice", [line(dn_detail="DNI-1")]))
	site.coverage.register.assert_not_called()


def test_a_plan_covers_the_unit_named_on_its_line_from_the_start_of_the_unit_warranty(site):
	site.standard = {"SN-1": date(2026, 1, 15)}
	module.on_sales_invoice_submit(document("Sales Invoice", [line("PLAN-2Y", covers_serial_no="SN-1")]))
	(plan,) = registered(site)
	assert (plan["coverage_item"], plan["serial_no"], plan["start_date"], plan["submit"]) == (
		"PLAN-2Y",
		"SN-1",
		date(2026, 1, 15),
		True,
	)


def test_a_plan_with_no_named_unit_covers_the_one_unit_on_the_invoice(site):
	invoice = document(
		"Sales Invoice", [line(bundle="B-2"), line("PLAN-2Y")], update_stock=1, posting_date="2026-10-20"
	)
	module.on_sales_invoice_submit(invoice)
	plan = next(k for k in registered(site) if k["coverage_item"] == "PLAN-2Y")
	assert (plan["serial_no"], plan["start_date"], plan["submit"]) == ("SN-3", POSTED, True)


def test_a_plan_with_no_unit_waits_as_a_draft(site):
	module.on_sales_invoice_submit(document("Sales Invoice", [line("PLAN-2Y")]))
	(plan,) = registered(site)
	assert (plan["serial_no"], plan["start_date"], plan["submit"]) == (None, POSTED, False)


def test_a_plan_with_two_units_on_the_invoice_is_not_given_one_of_them(site):
	invoice = document("Sales Invoice", [line(bundle="B-1"), line("PLAN-2Y")], update_stock=1)
	module.on_sales_invoice_submit(invoice)
	plan = next(k for k in registered(site) if k["coverage_item"] == "PLAN-2Y")
	assert (plan["serial_no"], plan["submit"]) == (None, False)


def test_a_credit_note_for_a_plan_voids_that_plan(site):
	credit = document("Sales Invoice", [line("PLAN-2Y")], is_return=1, return_against="SINV-1")
	module.on_sales_invoice_submit(credit)
	site.coverage.void_by_source.assert_called_once()
	assert site.coverage.void_by_source.call_args.args[:2] == ("Sales Invoice", "SINV-1")
	assert site.coverage.void_by_source.call_args.kwargs == {
		"coverage_item": "PLAN-2Y",
		"serial_no": None,
		"source_detail": None,
	}


def test_a_credit_note_for_one_of_two_plan_lines_voids_only_the_plan_of_its_unit(site):
	credit = document(
		"Sales Invoice", [line("PLAN-2Y", covers_serial_no="SN-1")], is_return=1, return_against="SINV-1"
	)
	module.on_sales_invoice_submit(credit)
	assert site.coverage.void_by_source.call_args.kwargs == {
		"coverage_item": "PLAN-2Y",
		"serial_no": "SN-1",
		"source_detail": None,
	}


def test_an_invoice_with_a_free_text_line_submits_and_makes_no_plan(site):
	module.on_sales_invoice_submit(document("Sales Invoice", [line(None)]))
	site.coverage.register.assert_not_called()


def test_a_credit_note_with_a_free_text_line_voids_nothing(site):
	module.on_sales_invoice_submit(
		document("Sales Invoice", [line(None)], is_return=1, return_against="SINV-1")
	)
	site.coverage.void_by_source.assert_not_called()


def test_with_the_invoice_date_setting_a_delivery_made_from_an_invoice_starts_on_the_invoice_date(site):
	site.starts_on = INVOICE_DATE
	site.frappe.db.get_value.side_effect = lambda doctype, name, field: {
		("Sales Invoice", "SINV-1", "posting_date"): "2026-10-02"
	}[(doctype, name, field)]
	delivery = document(
		"Delivery Note",
		[line(bundle="B-2", name="DNI-1", against_sales_invoice="SINV-1"), line(bundle="B-1", name="DNI-2")],
	)
	module.on_delivery_note_submit(delivery)
	assert [(k["serial_no"], k["start_date"], k["source_name"]) for k in registered(site)] == [
		("SN-3", date(2026, 10, 2), "DOC-1")
	]


def test_a_stock_return_invoice_voids_the_units_it_takes_back(site):
	credit = document(
		"Sales Invoice", [line(bundle="B-2")], is_return=1, update_stock=1, return_against="SINV-1"
	)
	module.on_sales_invoice_submit(credit)
	site.coverage.void_serial.assert_called_once()
	assert site.coverage.void_serial.call_args.args[0] == "SN-3"


def test_cancelling_a_document_voids_the_coverage_it_made(site):
	module.on_cancel(document("Delivery Note"))
	assert site.coverage.void_by_source.call_args.args[:2] == ("Delivery Note", "DOC-1")


def sale_state(site, docstatus=1, credit_rows=()):
	"""The source's docstatus, and the submitted credit note rows: (credit note, the invoice line it returns)."""
	site.frappe.db.get_value.side_effect = lambda doctype, name, field: docstatus
	site.frappe.get_all.side_effect = lambda doctype, filters, **_: [
		credit for credit, line in credit_rows if line == filters["sales_invoice_item"]
	]


def test_a_draft_of_a_cancelled_invoice_may_not_be_submitted(site):
	sale_state(site, docstatus=2)
	assert (
		module.ended_source("Sales Invoice", "SINV-1", "SII-1", "PLAN-2Y")
		== "Sales Invoice SINV-1 was cancelled."
	)


def test_with_two_plans_on_an_invoice_only_the_refunded_line_draft_is_refused(site):
	sale_state(site, credit_rows=[("CN-1", "SII-1")])
	assert module.ended_source("Sales Invoice", "SINV-1", "SII-1", "PLAN-2Y") == (
		"its plan line for PLAN-2Y on Sales Invoice SINV-1 was refunded on Sales Invoice CN-1."
	)
	assert module.ended_source("Sales Invoice", "SINV-1", "SII-2", "PLAN-2Y") is None


def test_a_price_change_credit_note_leaves_an_amended_standard_coverage_free_to_submit(site):
	sale_state(site, credit_rows=[("CN-1", "SII-1")])
	assert module.ended_source("Sales Invoice", "SINV-1", "SII-1", "TREADMILL") is None


def test_a_draft_of_a_live_sale_may_be_submitted(site):
	sale_state(site)
	assert module.ended_source("Sales Invoice", "SINV-1", "SII-1", "PLAN-2Y") is None
	assert module.ended_source(None, None, None, "PLAN-2Y") is None


def test_each_coverage_names_the_line_that_made_it(site):
	invoice = document(
		"Sales Invoice",
		[line(bundle="B-2", name="SII-1"), line("PLAN-2Y", name="SII-2", covers_serial_no="SN-3")],
		update_stock=1,
	)
	module.on_sales_invoice_submit(invoice)
	assert [(k["coverage_item"], k["source_detail"]) for k in registered(site)] == [
		("TREADMILL", "SII-1"),
		("PLAN-2Y", "SII-2"),
	]


def test_a_credit_note_voids_only_the_plan_its_line_made(site):
	credit = document(
		"Sales Invoice",
		[line("PLAN-2Y", sales_invoice_item="SII-2")],
		is_return=1,
		return_against="SINV-1",
	)
	module.on_sales_invoice_submit(credit)
	assert site.coverage.void_by_source.call_args.kwargs["source_detail"] == "SII-2"

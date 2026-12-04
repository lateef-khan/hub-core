# License: MIT
"""Checks of the RMA on a real ERP site: each outcome from request to done, with the ERP's own documents.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.rma.__tests__.test_live

Everything the tests make is rolled back at the end.
"""

import unittest
from contextlib import contextmanager
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from hub_erp.ai_agents.__tests__.live_agent import DRAFT, READ, make_agent
from hub_erp.service.apply import apply_service_fields, seed_service
from hub_erp.service.rma import actions

COMPANY = "Test Company"
CUSTOMER = "RMA Customer"
OTHER_CUSTOMER = "RMA Other Customer"
SUPPLIER = "RMA Supplier"
ITEM = "RMA-TREADMILL"
NEW_ITEM = "RMA-TREADMILL-NEW"
CLERK = "rma-clerk@example.com"
DISABLED_TYPE = "RMA Old Type"
# A sale long enough ago that a fresh warranty from today would end on another day than the old unit's.
SOLD_ON = add_days(nowdate(), -90)


@contextmanager
def as_user(email):
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user("Administrator")


def make_item(code, warranty_days=365):
	if not frappe.db.exists("Item", code):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"has_serial_no": 1,
				"warranty_period": warranty_days,
			}
		).insert()


def make_masters():
	frappe.set_user("Administrator")
	frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
	for doctype, field, name in (
		("Customer", "customer_name", CUSTOMER),
		("Customer", "customer_name", OTHER_CUSTOMER),
		("Supplier", "supplier_name", SUPPLIER),
	):
		if not frappe.db.exists(doctype, name):
			frappe.get_doc({"doctype": doctype, field: name}).insert()
	make_item(ITEM)
	make_item(NEW_ITEM)
	# Where a returned unit goes when its RMA Type names no warehouse.
	frappe.db.set_value("Company", COMPANY, "default_warehouse_for_sales_return", warehouse())
	if not frappe.db.exists("User", CLERK):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": CLERK,
				"first_name": "Clerk",
				"send_welcome_email": 0,
				"roles": [{"role": "Stock User"}, {"role": "Sales User"}],
			}
		).insert()
	if not frappe.db.exists("RMA Type", DISABLED_TYPE):
		frappe.get_doc(
			{"doctype": "RMA Type", "rma_type": DISABLED_TYPE, "outcome": "Repair", "disabled": 1}
		).insert()
	if not frappe.db.exists("RMA Type", "RMA Refund Only"):
		frappe.get_doc(
			{"doctype": "RMA Type", "rma_type": "RMA Refund Only", "outcome": "Refund", "receive_unit": 0}
		).insert()
	if not frappe.db.exists("RMA Type", "Return"):
		frappe.get_doc({"doctype": "RMA Type", "rma_type": "Return", "outcome": "Return"}).insert()


def warehouse():
	return frappe.db.get_value("Warehouse", {"company": COMPANY, "is_group": 0, "name": ("like", "Stores%")})


def serials(prefix, count):
	return [f"{prefix}-{n}" for n in range(1, count + 1)]


def stock_in(item, serial_nos, doctype="Stock Entry", supplier=None, posting_date=None):
	"""The units come into stock: a Purchase Receipt (so the Serial No remembers it) or a Material Receipt."""
	if doctype == "Purchase Receipt":
		doc = frappe.get_doc(
			{
				"doctype": "Purchase Receipt",
				"supplier": supplier or SUPPLIER,
				"company": COMPANY,
				"items": [
					{
						"item_code": item,
						"qty": len(serial_nos),
						"rate": 100,
						"warehouse": warehouse(),
						"use_serial_batch_fields": 1,
						"serial_no": "\n".join(serial_nos),
					}
				],
			}
		)
	else:
		doc = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"items": [
					{
						"item_code": item,
						"qty": len(serial_nos),
						"basic_rate": 100,
						"t_warehouse": warehouse(),
						"use_serial_batch_fields": 1,
						"serial_no": "\n".join(serial_nos),
					}
				],
			}
		)
	doc.update({"set_posting_time": int(bool(posting_date)), "posting_date": posting_date or nowdate()})
	doc.insert().submit()
	return doc


def deliver(item, serial_nos, customer=CUSTOMER, posting_date=None):
	note = frappe.get_doc(
		{
			"doctype": "Delivery Note",
			"customer": customer,
			"company": COMPANY,
			"set_posting_time": int(bool(posting_date)),
			"posting_date": posting_date or nowdate(),
			"items": [
				{
					"item_code": item,
					"qty": len(serial_nos),
					"rate": 1000,
					"warehouse": warehouse(),
					"use_serial_batch_fields": 1,
					"serial_no": "\n".join(serial_nos),
				}
			],
		}
	)
	note.insert().submit()
	return note


def sell(prefix, count=1, doctype="Stock Entry", posting_date=None):
	"""`count` new units, bought, in stock and delivered to the customer (on `posting_date`, default today)."""
	units = serials(prefix, count)
	stock_in(ITEM, units, doctype, posting_date=posting_date)
	return units, deliver(ITEM, units, posting_date=posting_date)


def make_rma(rma_type, *serial_nos, submit=True, **values):
	rma = frappe.get_doc(
		{
			"doctype": "RMA",
			"customer": CUSTOMER,
			"company": COMPANY,
			"items": [{"serial_no": serial_no, "rma_type": rma_type} for serial_no in serial_nos],
			**values,
		}
	).insert()
	if submit:
		rma.submit()
	return rma


def line(rma, n=0):
	return frappe.get_doc("RMA", rma.name).items[n]


def status(rma):
	return frappe.db.get_value("RMA", rma.name, "status")


def coverage_of(serial_no, docstatus=1):
	"""The unit's coverages, each with `ends`: its Components rows as (component, end date, lifetime)."""
	rows = frappe.get_all(
		"Warranty Coverage",
		filters={"serial_no": serial_no, "docstatus": docstatus},
		fields=["name", "status", "start_date", "source_doctype", "source_name"],
	)
	for row in rows:
		row.ends = frappe.get_all(
			"Warranty Coverage Component",
			filters={"parenttype": "Warranty Coverage", "parent": row.name},
			fields=["component", "end_date", "lifetime"],
			order_by="idx asc",
			as_list=True,
		)
	return rows


def serial(serial_no):
	return frappe.db.get_value(
		"Serial No", serial_no, ["status", "warehouse", "customer", "warranty_expiry_date"], as_dict=True
	)


def draft(made):
	doc = frappe.get_doc(made[0]["doctype"], made[0]["name"])
	assert doc.docstatus == 0
	return doc


class TestRMALive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()

	def test_the_types_the_fields_and_the_setting_are_made_and_a_second_run_changes_nothing(self):
		kinds = {
			row.name: (row.outcome, row.receive_unit)
			for row in frappe.get_all("RMA Type", fields=["name", "outcome", "receive_unit"])
		}
		assert kinds["Refund"] == ("Refund", 1)
		assert kinds["Replace"] == ("Replace", 1)
		assert kinds["Repair"][0] == "Repair"
		for doctype, fieldname in (
			("Warranty Claim", "rma"),
			("Shipment", "rma"),
			("Purchase Receipt", "supplier_rma_no"),
			("Support Settings", "rma_receipt_stock_entry_type"),
		):
			assert frappe.get_meta(doctype).has_field(fieldname), (doctype, fieldname)
		apply_service_fields()
		assert seed_service() == []

	def test_a_refund_that_takes_the_unit_back_runs_from_request_to_credit_note_and_voids_the_coverage(self):
		units, delivery = sell("RMA-R1")
		assert len(coverage_of(units[0])) == 1
		rma = make_rma("Refund", units[0])
		assert status(rma) == "Authorized"
		row = line(rma)
		assert (row.against_doctype, row.against_name) == ("Delivery Note", delivery.name)
		# The Item has no Warranty Terms, so its Warranty Period covers the whole unit.
		assert "Whole unit covered until" in row.coverage

		made = actions.receive(rma.name)
		note = draft(made)
		assert (note.doctype, note.is_return, note.issue_credit_note) == ("Delivery Note", 1, 1)
		assert [(r.item_code, r.qty) for r in note.items] == [(ITEM, -1)]
		assert line(rma).receipt_name == note.name
		note.submit()

		row = line(rma)
		assert (row.received_qty, str(row.received_on)) == (1, nowdate())
		assert row.credit_note and frappe.db.get_value("Sales Invoice", row.credit_note, "is_return") == 1
		assert status(rma) == "Completed"
		assert coverage_of(units[0]) == []
		assert serial(units[0]).status == "Active"

	def test_a_refund_that_keeps_the_unit_makes_a_credit_note_and_voids_the_coverage(self):
		units, delivery = sell("RMA-R2")
		invoice = frappe.get_doc(
			frappe.get_attr("erpnext.stock.doctype.delivery_note.delivery_note.make_sales_invoice")(
				delivery.name
			)
		)
		invoice.insert().submit()
		rma = make_rma("RMA Refund Only", units[0])
		assert actions.receive.__name__ and _fails(actions.receive, rma.name)
		note = draft(actions.make_credit_note(rma.name))
		assert (note.doctype, note.is_return, note.update_stock, note.return_against) == (
			"Sales Invoice",
			1,
			0,
			invoice.name,
		)
		note.submit()
		assert line(rma).credit_note == note.name
		assert status(rma) == "Completed"
		assert coverage_of(units[0]) == []
		assert serial(units[0]).status == "Delivered"

	def test_a_replacement_takes_the_old_unit_in_and_sends_a_new_one_with_the_old_end_dates(self):
		units, _delivery = sell("RMA-P1", posting_date=SOLD_ON)
		before = coverage_of(units[0])[0]
		rma = make_rma("Replace", units[0])

		entry = draft(actions.receive(rma.name))
		assert (entry.doctype, entry.purpose) == ("Stock Entry", "Material Receipt")
		assert entry.items[0].allow_zero_valuation_rate
		entry.submit()
		assert str(line(rma).received_on) == nowdate()
		assert status(rma) == "Received"
		assert serial(units[0]).status == "Active"

		order = draft(actions.make_replacement_order(rma.name))
		assert order.doctype == "Sales Order" and order.items[0].rate == 0
		assert order.items[0].given_under_warranty == 1
		order.submit()
		new_unit = "RMA-P1-NEW"
		stock_in(ITEM, [new_unit])
		note = frappe.get_attr("erpnext.selling.doctype.sales_order.sales_order.make_delivery_note")(
			order.name
		)
		note.items[0].update({"use_serial_batch_fields": 1, "serial_no": new_unit})
		note.insert().submit()

		row = line(rma)
		assert (row.replacement_serial_no, str(row.returned_on)) == (new_unit, nowdate())
		assert status(rma) == "Completed"
		assert coverage_of(units[0]) == []
		moved = coverage_of(new_unit)
		assert [(c.ends, c.start_date) for c in moved] == [(before.ends, before.start_date)]
		assert serial(new_unit).warranty_expiry_date == max(end for _part, end, _life in before.ends if end)

	def test_a_sales_invoice_that_updates_stock_cannot_deliver_a_replacement(self):
		units, _delivery = sell("RMA-P5", posting_date=SOLD_ON)
		rma = make_rma("Replace", units[0])
		order = draft(actions.make_replacement_order(rma.name))
		order.submit()
		new_unit = "RMA-P5-NEW"
		stock_in(ITEM, [new_unit])
		invoice = frappe.get_attr("erpnext.selling.doctype.sales_order.sales_order.make_sales_invoice")(
			order.name
		)
		invoice.update_stock = 1
		invoice.items[0].update(
			{"warehouse": warehouse(), "use_serial_batch_fields": 1, "serial_no": new_unit}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "Deliver an RMA replacement on a Delivery Note"):
			invoice.insert()
		assert line(rma).returned_on is None
		assert coverage_of(new_unit) == []

	def test_a_delivery_note_finishes_only_the_lines_whose_order_rows_it_delivers(self):
		units, _delivery = sell("RMA-P2", count=2, posting_date=SOLD_ON)
		before = coverage_of(units[1])[0]
		rma = make_rma("Replace", *units)
		order = draft(actions.make_replacement_order(rma.name))
		order.items[1].item_code = NEW_ITEM
		order.save().submit()
		new_unit = "RMA-P2-NEW"
		stock_in(NEW_ITEM, [new_unit])
		note = frappe.get_attr("erpnext.selling.doctype.sales_order.sales_order.make_delivery_note")(
			order.name
		)
		note.set("items", [note.items[1]])
		note.items[0].update({"use_serial_batch_fields": 1, "serial_no": new_unit})
		note.insert().submit()

		first, second = line(rma), line(rma, 1)
		assert (first.returned_on, first.replacement_serial_no) == (None, None)
		assert (second.replacement_serial_no, second.delivery_note) == (new_unit, note.name)
		assert len(coverage_of(units[0])) == 1
		assert [c.ends for c in coverage_of(new_unit)] == [before.ends]

		note.cancel()
		second = line(rma, 1)
		assert (second.returned_on, second.replacement_serial_no, second.delivery_note) == (None, None, None)

	def test_a_replacement_delivered_again_after_a_cancel_keeps_the_old_end_dates(self):
		units, _delivery = sell("RMA-P3", posting_date=SOLD_ON)
		before = coverage_of(units[0])[0]
		rma = make_rma("Replace", units[0])
		order = draft(actions.make_replacement_order(rma.name))
		order.submit()
		first, second = "RMA-P3-NEW1", "RMA-P3-NEW2"
		stock_in(ITEM, [first, second])
		make_note = frappe.get_attr("erpnext.selling.doctype.sales_order.sales_order.make_delivery_note")

		note = make_note(order.name)
		note.items[0].update({"use_serial_batch_fields": 1, "serial_no": first})
		note.insert().submit()
		note.cancel()
		assert (coverage_of(units[0]), coverage_of(first)) == ([], [])
		assert line(rma).returned_on is None

		again = make_note(order.name)
		again.items[0].update({"use_serial_batch_fields": 1, "serial_no": second})
		again.insert().submit()
		assert line(rma).replacement_serial_no == second
		assert [(c.ends, c.start_date) for c in coverage_of(second)] == [(before.ends, before.start_date)]
		assert coverage_of(units[0]) == []
		assert frappe.db.get_value("Warranty Coverage", before.name, "docstatus") == 2

	def test_billing_a_replacement_when_the_warranty_starts_on_the_invoice_gives_it_no_second_coverage(self):
		old = frappe.db.get_single_value("Support Settings", "warranty_starts_on")
		self.addCleanup(frappe.db.set_single_value, "Support Settings", "warranty_starts_on", old)
		frappe.db.set_single_value("Support Settings", "warranty_starts_on", "Invoice date")
		make_invoice = frappe.get_attr("erpnext.stock.doctype.delivery_note.delivery_note.make_sales_invoice")
		units, delivery = sell("RMA-P4", posting_date=SOLD_ON)
		sale = make_invoice(delivery.name)
		sale.update({"set_posting_time": 1, "posting_date": SOLD_ON})
		sale.insert().submit()
		before = coverage_of(units[0])[0]
		rma = make_rma("Replace", units[0])
		order = draft(actions.make_replacement_order(rma.name))
		order.submit()
		new_unit = "RMA-P4-NEW"
		stock_in(ITEM, [new_unit])
		note = frappe.get_attr("erpnext.selling.doctype.sales_order.sales_order.make_delivery_note")(
			order.name
		)
		note.items[0].update({"use_serial_batch_fields": 1, "serial_no": new_unit})
		note.insert().submit()

		make_invoice(note.name).insert().submit()
		assert [(c.ends, c.start_date) for c in coverage_of(new_unit)] == [(before.ends, before.start_date)]

	def test_a_repair_line_that_becomes_a_refund_after_it_arrived_can_still_be_received(self):
		units, _delivery = sell("RMA-X2")
		rma = make_rma("Repair", units[0])
		actions.mark_received(rma.name)
		doc = frappe.get_doc("RMA", rma.name)
		doc.items[0].rma_type = "Refund"
		doc.save()
		row = line(rma)
		assert (row.received_on, row.receive_unit) == (None, 1)
		assert draft(actions.receive(rma.name)).doctype == "Delivery Note"
		assert _fails(actions.return_to_supplier, rma.name)

	def test_a_repair_keeps_the_unit_out_of_stock_and_is_done_when_the_claim_is_closed_and_the_unit_is_back(
		self,
	):
		units, _delivery = sell("RMA-F1")
		stamp = serial(units[0])
		issue = frappe.get_doc(
			{
				"doctype": "Issue",
				"subject": "Belt slips",
				"customer": CUSTOMER,
				"company": COMPANY,
				"serial_no": units[0],
			}
		).insert()
		rma = make_rma("Repair", units[0], issue=issue.name)

		assert _fails(actions.mark_returned, rma.name)
		actions.mark_received(rma.name)
		assert (str(line(rma).received_on), status(rma)) == (nowdate(), "Received")
		made = actions.make_warranty_claim(rma.name, line(rma).name)
		claim = frappe.get_doc("Warranty Claim", made[0]["name"])
		assert (claim.rma, claim.issue, claim.serial_no) == (rma.name, issue.name, units[0])
		assert line(rma).warranty_claim == claim.name
		assert _fails(actions.mark_returned, rma.name)

		claim.update(
			{"status": "Closed", "resolution_date": nowdate(), "resolution_details": "New belt."}
		).save()
		actions.mark_returned(rma.name)
		assert str(line(rma).returned_on) == nowdate()
		assert status(rma) == "Completed"
		assert serial(units[0]) == stamp  # never in stock: the Serial No was not touched
		assert len(coverage_of(units[0])) == 1

	def test_a_return_as_it_came_is_done_when_the_unit_goes_back(self):
		units, _delivery = sell("RMA-T1")
		rma = make_rma("Return", units[0])
		actions.mark_received(rma.name, received_on=add_days(nowdate(), -1))
		assert str(line(rma).received_on) == add_days(nowdate(), -1)
		actions.mark_returned(rma.name)
		assert status(rma) == "Completed"
		with self.assertRaises(frappe.ValidationError):
			actions.mark_received(rma.name, received_on=add_days(nowdate(), 3))

	def test_a_unit_that_is_in_stock_goes_back_to_the_supplier_it_came_from(self):
		units, _delivery = sell("RMA-S1", doctype="Purchase Receipt")
		rma = make_rma("Refund", units[0])
		draft(actions.receive(rma.name)).submit()
		made = actions.return_to_supplier(rma.name, supplier_rma_no="SUP-77")
		back = draft(made)
		assert (back.doctype, back.is_return, back.supplier_rma_no, back.supplier) == (
			"Purchase Receipt",
			1,
			"SUP-77",
			SUPPLIER,
		)
		assert line(rma).supplier_return == back.name
		back.cancel() if back.docstatus else None
		back.delete()
		assert line(rma).supplier_return is None

	def test_cancelling_the_receipt_takes_the_unit_off_the_line_again(self):
		units, _delivery = sell("RMA-C1")
		rma = make_rma("Replace", units[0])
		entry = draft(actions.receive(rma.name))
		entry.submit()
		assert status(rma) == "Received"
		entry.cancel()
		row = line(rma)
		assert (row.received_on, row.receipt_name) == (None, None)
		assert status(rma) == "Authorized"
		assert draft(actions.receive(rma.name))

	def test_an_rma_cannot_be_cancelled_once_a_unit_has_moved(self):
		units, _delivery = sell("RMA-C2", count=2)
		moved, idle = make_rma("Return", units[0]), make_rma("Return", units[1])
		actions.mark_received(moved.name)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("RMA", moved.name).cancel()
		frappe.get_doc("RMA", idle.name).cancel()
		assert status(idle) == "Cancelled"

	def test_the_buttons_need_an_authorized_rma_and_a_line_they_fit(self):
		units, _delivery = sell("RMA-B1")
		rma = make_rma("Repair", units[0], submit=False)
		assert _fails(actions.mark_received, rma.name)
		rma.submit()
		assert _fails(actions.receive, rma.name)
		assert _fails(actions.make_replacement_order, rma.name)

	def test_a_repair_line_becomes_a_replacement_while_its_claim_is_open_and_a_turned_off_type_cannot_be_picked(
		self,
	):
		units, _delivery = sell("RMA-X1", count=2)
		rma = make_rma("Repair", units[0])
		doc = frappe.get_doc("RMA", rma.name)
		doc.items[0].rma_type = "Replace"
		doc.save()
		assert frappe.db.get_value("RMA Item", doc.items[0].name, "outcome") == "Replace"
		doc.items[0].rma_type = "Return"
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		with self.assertRaises(frappe.ValidationError):
			make_rma(DISABLED_TYPE, units[1])

	def test_an_rma_opens_from_a_delivery_note_a_serial_no_and_an_issue(self):
		units, delivery = sell("RMA-M1", count=2)
		from_note = actions.make_rma("Delivery Note", delivery.name)
		assert from_note.customer == CUSTOMER
		assert [(row.serial_no, row.against_name) for row in from_note.items] == [
			(unit, delivery.name) for unit in units
		]
		from_serial = actions.make_rma("Serial No", units[0])
		assert [(row.serial_no, row.item_code) for row in from_serial.items] == [(units[0], ITEM)]
		issue = frappe.get_doc(
			{
				"doctype": "Issue",
				"subject": "Noise",
				"customer": CUSTOMER,
				"company": COMPANY,
				"serial_no": units[1],
			}
		).insert()
		from_issue = actions.make_rma("Issue", issue.name)
		assert (from_issue.issue, from_issue.items[0].serial_no) == (issue.name, units[1])

	def test_a_sale_to_another_customer_is_refused(self):
		units, _delivery = sell("RMA-W1")
		with self.assertRaises(frappe.ValidationError):
			make_rma("Refund", units[0], customer=OTHER_CUSTOMER)

	def test_the_agent_opens_a_draft_and_a_person_authorizes_it_and_the_agent_cannot_record_a_unit(self):
		units, _delivery = sell("RMA-A1")
		agent = make_agent(
			"rma-test",
			{"RMA": DRAFT, **dict.fromkeys(("RMA Type", "Serial No", "Customer", "Item", "Company"), READ)},
		)
		with as_user(agent):
			rma = make_rma("Repair", units[0], submit=False)
			with self.assertRaises(frappe.PermissionError):
				rma.submit()
		saved = frappe.db.get_value("RMA", rma.name, ["docstatus", "owner"], as_dict=True)
		assert (saved.docstatus, saved.owner) == (0, "hub-ai-rma-test@erp.invalid")
		frappe.get_doc("RMA", rma.name).submit()
		with as_user(agent), self.assertRaises(frappe.PermissionError):
			actions.mark_received(rma.name)

	def test_a_clerk_with_write_but_no_submit_works_the_buttons_of_an_authorized_rma(self):
		units, _delivery = sell("RMA-K1")
		rma = make_rma("Return", units[0])
		with as_user(CLERK):
			actions.mark_received(rma.name)
		assert line(rma).received_on


def _fails(function, *args):
	try:
		function(*args)
	except frappe.ValidationError, frappe.PermissionError:
		return True
	return False

# License: MIT
"""Checks of parts and billing on a real ERPNext site: the Quotation, Sales Order and Sales Invoice made from a Warranty
Claim, the free lines of covered parts and where their cost goes, the labor of a visit's Timesheet, the totals line,
and the Stock Entry of the parts that came out.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with
Frappe mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_billing

Everything the tests make is rolled back at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
from erpnext.selling.doctype.quotation.quotation import make_sales_order as order_from_quotation
from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, flt, now_datetime

from hub_erp.service import billing, warranty_gate
from hub_erp.service.__tests__.test_live_claims import (
	COMPANY,
	CUSTOMER,
	OTHER_UNIT,
	OUTSIDER,
	PART,
	PARTS_COMPONENT,
	UNIT,
	WORK_COMPONENT,
	as_user,
	cover,
	list_item,
	make_claim,
	make_item,
	make_masters,
)
from hub_erp.service.agent_access.rights import USER as AGENT
from hub_erp.service.apply import apply_service_fields, seed_service

BELT = PART  # a stock part: 40.00 in stock, sold at 60.00
BOARD = "SB-BOARD"  # a stock part: 100.00 in stock, sold at 249.00
LABOR = "SB-LABOR"  # the service Item of the labor line
ACTIVITY = "SB Repair"  # billed at 95.00 an hour
STORES = "Stores - TC"
DEFECTIVE = "SB Defective - TC"
WARRANTY_EXPENSE = "SB Warranty Expense - TC"
TASK_SUBJECT = "SB visit"


def part(action="Add", item_code=BELT, qty=1, covered=0, **values):
	return {"action": action, "item_code": item_code, "qty": qty, "covered": covered, **values}


def new_claim(parts, serial_no=UNIT, **values):
	claim = make_claim(serial_no=serial_no, **values)
	for row in parts:
		claim.append("parts", row)
	return claim.insert()


def insert(doc):
	"""A mapped document as the form saves it."""
	return doc.insert()


def receive(item_code, qty, rate):
	frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"items": [{"item_code": item_code, "qty": qty, "t_warehouse": STORES, "basic_rate": rate}],
		}
	).submit()


def price(item_code, rate):
	if not frappe.db.exists("Item Price", {"item_code": item_code, "price_list": "Standard Selling"}):
		frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": item_code,
				"price_list": "Standard Selling",
				"price_list_rate": rate,
				"selling": 1,
			}
		).insert()


def make_task(claim):
	return frappe.get_doc(
		{"doctype": "Task", "subject": TASK_SUBJECT, "warranty_claim": claim.name, "company": COMPANY}
	).insert()


def log_time(task, hours):
	start = now_datetime()
	timesheet = frappe.get_doc(
		{
			"doctype": "Timesheet",
			"company": COMPANY,
			"time_logs": [
				{
					"activity_type": ACTIVITY,
					"from_time": start,
					"to_time": add_to_date(start, hours=hours),
					"hours": hours,
					"task": task.name,
				}
			],
		}
	)
	timesheet.insert()
	return timesheet.submit()


class TestBillingLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		cover(UNIT, parts_days=365, labor_days=-1)
		cover(OTHER_UNIT, parts_days=365, labor_days=365)
		make_item(BOARD)
		if not frappe.db.exists("Item", LABOR):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": LABOR,
					"item_group": "All Item Groups",
					"stock_uom": "Hour",
					"is_stock_item": 0,
				}
			).insert()
		if not frappe.db.exists("Activity Type", ACTIVITY):
			frappe.get_doc(
				{"doctype": "Activity Type", "activity_type": ACTIVITY, "billing_rate": 95}
			).insert()
		if not frappe.db.exists("Warehouse", DEFECTIVE):
			frappe.get_doc(
				{"doctype": "Warehouse", "warehouse_name": "SB Defective", "company": COMPANY}
			).insert()
		if not frappe.db.exists("Account", WARRANTY_EXPENSE):
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": "SB Warranty Expense",
					"company": COMPANY,
					"parent_account": frappe.db.get_value(
						"Account",
						{
							"company": COMPANY,
							"root_type": "Expense",
							"is_group": 1,
							"parent_account": ["is", "set"],
						},
					),
				}
			).insert()
		frappe.db.set_value("Company", COMPANY, "warranty_expense_account", WARRANTY_EXPENSE)
		list_item(WORK_COMPONENT, LABOR)
		frappe.db.set_single_value("Support Settings", "labor_item", LABOR)
		# The board is in no component, so this component covers it.
		frappe.db.set_single_value("Support Settings", "unlisted_parts_component", PARTS_COMPONENT)
		frappe.db.set_single_value("Support Settings", "defective_parts_warehouse", DEFECTIVE)
		receive(BELT, 20, 40)
		receive(BOARD, 20, 100)
		price(BELT, 60)
		price(BOARD, 249)

	def test_the_fields_are_made_and_a_second_run_changes_nothing(self):
		for doctype, fieldname in (
			("Support Settings", "defective_parts_warehouse"),
			("Support Settings", "removed_parts_stock_entry_type"),
			("Support Settings", "labor_item"),
			("Quotation", "warranty_claim"),
			("Sales Order", "warranty_claim"),
			("Sales Invoice", "warranty_claim"),
			("Quotation Item", "warranty_claim_part"),
			("Sales Order Item", "given_under_warranty"),
			("Delivery Note Item", "given_under_warranty"),
			("Sales Invoice Item", "warranty_claim_part"),
			("Warranty Claim", "billing_summary"),
		):
			assert frappe.get_meta(doctype).has_field(fieldname), (doctype, fieldname)
		apply_service_fields()
		assert seed_service() == []

	def test_the_sales_order_has_a_line_per_add_part_and_a_covered_part_is_free(self):
		claim = new_claim(
			[part(item_code=BOARD, qty=2, covered=1), part(item_code=BELT, qty=3), part("Remove", BOARD)]
		)
		order = billing.make_sales_order(claim.name)
		assert order.doctype == "Sales Order" and order.docstatus == 0 and not order.name
		assert [(line.item_code, line.qty, line.rate) for line in order.items] == [
			(BOARD, 2, 0),
			(BELT, 3, 60),
		]
		assert [line.given_under_warranty for line in order.items] == [1, 0]
		assert [line.warranty_claim_part for line in order.items] == [
			claim.parts[0].name,
			claim.parts[1].name,
		]
		assert (order.customer, order.company, order.warranty_claim) == (CUSTOMER, COMPANY, claim.name)
		assert order.net_total == 180  # 3 belts at 60.00; the boards are free

	def test_a_saved_order_tells_the_claim_and_its_parts_and_a_second_order_takes_only_new_parts(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		order = insert(billing.make_sales_order(claim.name))
		claim.reload()
		assert claim.sales_order == order.name
		assert claim.parts[0].sales_order_item == order.items[0].name
		with self.assertRaises(frappe.ValidationError):
			billing.make_sales_order(claim.name)
		claim.append("parts", part(item_code=BOARD, qty=1))
		claim.save()
		more = billing.make_sales_order(claim.name)
		assert [line.item_code for line in more.items] == [BOARD]

	def test_cancelling_the_order_gives_the_parts_back_to_the_claim(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		order = insert(billing.make_sales_order(claim.name))
		order.submit()
		order.cancel()
		claim.reload()
		assert claim.sales_order is None and claim.parts[0].sales_order_item is None
		assert [line.item_code for line in billing.make_sales_order(claim.name).items] == [BELT]

	def test_deleting_a_draft_order_gives_the_parts_back_to_the_claim(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		order = insert(billing.make_sales_order(claim.name))
		frappe.delete_doc("Sales Order", order.name)
		claim.reload()
		assert claim.sales_order is None and claim.parts[0].sales_order_item is None

	def test_a_quotation_holds_the_parts_and_its_order_carries_the_claim_and_the_free_lines(self):
		claim = new_claim([part(item_code=BOARD, qty=1, covered=1), part(item_code=BELT, qty=2)])
		quotation = insert(billing.make_quotation(claim.name))
		assert (quotation.quotation_to, quotation.party_name) == ("Customer", CUSTOMER)
		assert [(line.rate, line.given_under_warranty) for line in quotation.items] == [(0, 1), (60, 0)]
		with self.assertRaises(frappe.ValidationError):
			billing.make_sales_order(claim.name)
		quotation.submit()
		order = order_from_quotation(quotation.name)
		assert order.warranty_claim == claim.name
		assert [(line.rate, line.given_under_warranty) for line in order.items] == [(0, 1), (60, 0)]
		assert [line.warranty_claim_part for line in order.items] == [row.name for row in claim.parts]

	def test_a_lost_quotation_holds_nothing(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		quotation = insert(billing.make_quotation(claim.name))
		quotation.submit()
		frappe.db.set_value("Quotation", quotation.name, "status", "Lost")
		assert [line.item_code for line in billing.make_sales_order(claim.name).items] == [BELT]

	def test_the_cost_of_a_free_line_goes_to_the_warranty_expense_account(self):
		claim = new_claim([part(item_code=BOARD, qty=2, covered=1), part(item_code=BELT, qty=1)])
		order = insert(billing.make_sales_order(claim.name))
		order.submit()
		get_payment_entry("Sales Order", order.name).insert().submit()
		note = insert(make_delivery_note(order.name))
		assert [line.given_under_warranty for line in note.items] == [1, 0]
		free, paid = note.items
		assert free.expense_account == WARRANTY_EXPENSE and paid.expense_account != WARRANTY_EXPENSE
		note.submit()
		cost = frappe.get_all(
			"GL Entry", filters={"voucher_no": note.name, "account": WARRANTY_EXPENSE}, pluck="debit"
		)
		assert sum(cost) == 200  # 2 boards at 100.00 in stock

	def test_the_totals_line_adds_the_parts_and_the_time(self):
		claim = new_claim(
			[part(item_code=BOARD, qty=2, covered=1), part(item_code=BELT, qty=1), part("Remove", BOARD)]
		)
		log_time(make_task(claim), hours=2)
		summary = billing.billing_summary(claim.name)
		assert summary["warranty_cost"] == 200  # 2 boards at 100.00 in stock
		assert summary["parts_amount"] == 60
		assert (summary["labor_hours"], summary["labor_amount"]) == (2, 190)
		assert summary["customer_pays"] == 250
		assert (summary["to_order"], summary["to_receive"], summary["can_invoice"]) == (2, 1, True)

	def test_covered_labor_is_not_billed(self):
		claim = new_claim([part(item_code=BELT, qty=1)], serial_no=OTHER_UNIT)  # its labor is covered
		assert warranty_gate.labor_covered(claim.name)
		log_time(make_task(claim), hours=2)
		summary = billing.billing_summary(claim.name)
		assert (summary["labor_hours"], summary["labor_amount"]) == (0, 0)
		assert summary["can_invoice"] is False

	def test_the_invoice_bills_the_order_and_the_visits_time_and_marks_the_timesheet_billed(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		order = insert(billing.make_sales_order(claim.name))
		order.submit()
		timesheet = log_time(make_task(claim), hours=2)
		invoice = billing.make_sales_invoice(claim.name)
		assert invoice.warranty_claim == claim.name
		lines = {line.item_code: line for line in invoice.items}
		assert (lines[BELT].qty, lines[BELT].rate) == (1, 60)
		assert (lines[LABOR].qty, lines[LABOR].rate, lines[LABOR].amount) == (2, 95, 190)
		assert [(row.time_sheet, row.billing_hours, row.billing_amount) for row in invoice.timesheets] == [
			(timesheet.name, 2, 190)
		]
		invoice.insert().submit()
		assert frappe.db.get_value("Timesheet", timesheet.name, "status") == "Billed"
		assert flt(frappe.db.get_value("Sales Order", order.name, "per_billed")) == 100
		assert billing.billing_summary(claim.name)["can_invoice"] is False
		with self.assertRaises(frappe.ValidationError):
			billing.make_sales_invoice(claim.name)

	def test_an_invoice_of_time_alone_needs_the_labor_item(self):
		claim = new_claim([])
		log_time(make_task(claim), hours=1)
		frappe.db.set_single_value("Support Settings", "labor_item", None)
		try:
			with self.assertRaises(frappe.ValidationError):
				billing.make_sales_invoice(claim.name)
		finally:
			frappe.db.set_single_value("Support Settings", "labor_item", LABOR)
		invoice = billing.make_sales_invoice(claim.name)
		assert [(line.item_code, line.qty, line.rate) for line in invoice.items] == [(LABOR, 1, 95)]

	def test_a_removed_part_comes_into_the_defective_warehouse_at_zero_value(self):
		claim = new_claim([part("Remove", BOARD, qty=2), part("Remove", BELT, qty=1, warehouse=STORES)])
		before = frappe.db.get_value("Bin", {"item_code": BOARD, "warehouse": DEFECTIVE}, "actual_qty") or 0
		made = billing.receive_removed_parts(claim.name)
		assert [item["doctype"] for item in made] == ["Stock Entry"]
		entry = frappe.get_doc("Stock Entry", made[0]["name"])
		assert entry.docstatus == 0 and entry.purpose == "Material Receipt"
		assert [(line.item_code, line.qty, line.t_warehouse) for line in entry.items] == [
			(BOARD, 2, DEFECTIVE),
			(BELT, 1, STORES),
		]
		claim.reload()
		assert {row.stock_entry for row in claim.parts} == {entry.name}
		with self.assertRaises(frappe.ValidationError):
			billing.receive_removed_parts(claim.name)
		entry.submit()
		after = frappe.db.get_value("Bin", {"item_code": BOARD, "warehouse": DEFECTIVE}, "actual_qty")
		assert after - before == 2
		assert frappe.db.get_value("Bin", {"item_code": BOARD, "warehouse": DEFECTIVE}, "valuation_rate") == 0

	def test_a_deleted_receipt_lets_the_part_be_received_again(self):
		claim = new_claim([part("Remove", BELT, qty=1)])
		entry = billing.receive_removed_parts(claim.name)[0]["name"]
		frappe.delete_doc("Stock Entry", entry)
		assert frappe.db.get_value("Warranty Claim Part", claim.parts[0].name, "stock_entry") is None
		again = billing.receive_removed_parts(claim.name)[0]["name"]  # a new draft may reuse the number
		assert frappe.db.get_value("Warranty Claim Part", claim.parts[0].name, "stock_entry") == again
		assert frappe.db.get_value("Stock Entry", again, "docstatus") == 0

	def test_a_cancelled_receipt_lets_the_part_be_received_again(self):
		claim = new_claim([part("Remove", BELT, qty=1)])
		entry = frappe.get_doc("Stock Entry", billing.receive_removed_parts(claim.name)[0]["name"])
		entry.submit()
		entry.cancel()
		assert frappe.db.get_value("Warranty Claim Part", claim.parts[0].name, "stock_entry") is None
		assert billing.receive_removed_parts(claim.name)[0]["name"] != entry.name

	def test_a_removed_part_with_no_warehouse_anywhere_is_refused(self):
		claim = new_claim([part("Remove", BELT, qty=1)])
		frappe.db.set_single_value("Support Settings", "defective_parts_warehouse", None)
		try:
			with self.assertRaises(frappe.ValidationError):
				billing.receive_removed_parts(claim.name)
		finally:
			frappe.db.set_single_value("Support Settings", "defective_parts_warehouse", DEFECTIVE)

	def test_a_cancelled_claim_makes_nothing(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		claim.status = "Cancelled"
		claim.save()
		for method in (billing.make_quotation, billing.make_sales_order, billing.make_sales_invoice):
			with self.assertRaises(frappe.ValidationError):
				method(claim.name)

	def test_a_user_who_cannot_read_claims_is_refused(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		with as_user(OUTSIDER):
			for method in (billing.make_sales_order, billing.billing_summary, billing.receive_removed_parts):
				with self.assertRaises(frappe.PermissionError):
					method(claim.name)

	def test_the_ai_agent_opens_the_drafts_and_cannot_submit_them(self):
		claim = new_claim([part(item_code=BELT, qty=1), part("Remove", BOARD)])
		with as_user(AGENT):
			order = insert(billing.make_sales_order(claim.name))
			entry = frappe.get_doc("Stock Entry", billing.receive_removed_parts(claim.name)[0]["name"])
			assert (order.docstatus, entry.docstatus, order.owner) == (0, 0, AGENT)
			with self.assertRaises(frappe.PermissionError):
				order.submit()

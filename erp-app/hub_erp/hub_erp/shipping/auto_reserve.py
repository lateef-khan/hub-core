# License: MIT
"""Reserves stock for waiting orders by itself when stock comes in, so staff need not click "Reserve stock".

ERPNext reserves by itself only when a Sales Order is submitted with stock on hand, or when a Purchase Receipt comes
from a Purchase Order made for the order (Stock Settings > "Auto Reserve Stock for Sales Order on Purchase"). Stock
from any other document reserves nothing. So any Stock Ledger Entry that adds stock to a warehouse starts a
background job, one per document: a Purchase Receipt, a Stock Entry receipt or transfer, a Stock Reconciliation, a
customer return, and the entry a cancelled Delivery Note makes. Every one of them writes Stock Ledger Entries, so one
hook on that DocType covers them all.

The job runs "Reserve stock" (`actions.reserve_order`, the code the button uses) as Administrator, for the orders in
Back ordered, and with "Allow part shipments" the partly reserved ones in Ready, that have a line waiting for an item
in a warehouse the document added. It takes them in queue order, and the ship queue's two choices in Stock Settings
apply as they do for the button. Each order it reserves gets a comment that names the document.

It runs only while ERPNext's Stock Settings > "Auto Reserve Stock" is on. The button stays for a company that turns
it off, and for after a priority change. One order that fails is logged in the Error Log and the others go on.
"""

import frappe
from frappe.utils import flt, get_link_to_form

from hub_erp.shipping.actions import in_queue_order, reserve_order
from hub_erp.shipping.orders import SALES_ORDER
from hub_erp.shipping.settings import STOCK_SETTINGS, fill_whole_orders_first, part_shipments_allowed
from hub_erp.shipping.stage import BACK_ORDERED, READY

AUTO_RESERVE_FIELD = "auto_reserve_stock"
STOCK_LEDGER_ENTRY = "Stock Ledger Entry"
SYSTEM_USER = "Administrator"
# The documents this request has already queued a job for: a document writes one entry per line.
QUEUED_FLAG = "hub_erp_auto_reserve_queued"


def auto_reserve_on() -> bool:
	return bool(frappe.db.get_single_value(STOCK_SETTINGS, AUTO_RESERVE_FIELD))


def on_stock_added(doc, method=None) -> None:
	"""Stock Ledger Entry `on_submit`. Queues the job, after the commit, once for the document of the entry."""
	if flt(doc.actual_qty) <= 0 or not auto_reserve_on():
		return

	queued = frappe.flags.get(QUEUED_FLAG)
	if queued is None:
		queued = frappe.flags[QUEUED_FLAG] = set()

	voucher = (doc.voucher_type, doc.voucher_no)
	if voucher in queued:
		return

	queued.add(voucher)
	frappe.enqueue(
		"hub_erp.shipping.auto_reserve.reserve_after_stock_added",
		queue="long",
		enqueue_after_commit=True,
		voucher_type=doc.voucher_type,
		voucher_no=doc.voucher_no,
	)


def stock_added(voucher_type: str, voucher_no: str) -> set[tuple[str, str]]:
	"""The (item, warehouse) pairs the document added stock to."""
	rows = frappe.get_all(
		STOCK_LEDGER_ENTRY,
		filters={"voucher_type": voucher_type, "voucher_no": voucher_no, "actual_qty": (">", 0)},
		fields=["item_code", "warehouse"],
	)
	return {(row.item_code, row.warehouse) for row in rows}


def waiting_orders(wanted: set[tuple[str, str]], part_shipments: bool) -> list[str]:
	"""The orders in queue order that may have a line waiting for the stock. `reserve_order` checks each line."""
	stages = [BACK_ORDERED, READY] if part_shipments else [BACK_ORDERED]
	names = frappe.get_all(
		SALES_ORDER,
		filters=[
			["docstatus", "=", 1],
			["ship_stage", "in", stages],
			["Sales Order Item", "item_code", "in", sorted({item for item, _ in wanted})],
			["Sales Order Item", "warehouse", "in", sorted({warehouse for _, warehouse in wanted})],
		],
		pluck="name",
	)
	return in_queue_order(list(dict.fromkeys(names)))


def reserve_after_stock_added(voucher_type: str, voucher_no: str) -> dict:
	"""The background job. Returns the orders it reserved, and the ones that failed."""
	result = {"reserved": [], "failed": []}
	if not auto_reserve_on():
		return result

	frappe.set_user(SYSTEM_USER)
	wanted = stock_added(voucher_type, voucher_no)
	if not wanted:
		return result

	whole_orders = fill_whole_orders_first()
	part_shipments = part_shipments_allowed()
	for name in waiting_orders(wanted, part_shipments):
		try:
			outcome, entry = reserve_order(name, None, whole_orders, part_shipments, wanted)
		except Exception:
			frappe.db.rollback()
			log_failure(name, voucher_type, voucher_no, frappe.get_traceback())
			result["failed"].append(name)
			continue

		if outcome == "failed":
			log_failure(name, voucher_type, voucher_no, entry["error"])
			result["failed"].append(name)
		elif outcome == "reserved":
			note_receipt(name, voucher_type, voucher_no)
			result["reserved"].append(name)
	return result


def note_receipt(order: str, voucher_type: str, voucher_no: str) -> None:
	"""A comment on the order that names the document whose stock it was reserved after."""
	frappe.get_doc(SALES_ORDER, order).add_comment(
		"Info", f"Stock reserved after {get_link_to_form(voucher_type, voucher_no)} added stock."
	)


def log_failure(order: str, voucher_type: str, voucher_no: str, message: str) -> None:
	frappe.log_error(
		title=f"Auto reserve stock failed for {order} after {voucher_type} {voucher_no}",
		message=message,
		reference_doctype=SALES_ORDER,
		reference_name=order,
	)

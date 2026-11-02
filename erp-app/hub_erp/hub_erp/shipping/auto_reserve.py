# License: MIT
"""Reserves stock for waiting orders by itself when stock comes in, so staff need not click "Reserve stock".

ERPNext reserves by itself only when a Sales Order is submitted with stock on hand, or when a Purchase Receipt comes
from a Purchase Order made for the order (Stock Settings > "Auto Reserve Stock for Sales Order on Purchase"). Stock
from any other document reserves nothing. So any Stock Ledger Entry that adds stock to a warehouse starts a
background job, one per document: a Purchase Receipt, a Stock Entry receipt or transfer, a Stock Reconciliation, a
customer return, and the entry a cancelled Delivery Note makes. Every one of them writes Stock Ledger Entries, so one
hook on that DocType covers them all. A Stock Reconciliation of an item with no batch or serial number writes an
`actual_qty` of 0 and only the new balance, so for it the rise over the balance before counts as the stock added, as
ERPNext's own `get_stock_reco_qty_shift` works it out.

The job runs "Reserve stock" (`actions.reserve_order`, the code the button uses) as Administrator, for the orders in
Back ordered, and with "Allow part shipments" the partly reserved ones in Ready, that have a line waiting for an item
in a warehouse the document added. It takes them in queue order, and the ship queue's two choices in Stock Settings
apply as they do for the button. Each order it reserves gets a comment that names the document, and is committed
on its own.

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
STOCK_RECONCILIATION = "Stock Reconciliation"
SYSTEM_USER = "Administrator"
# The documents this request has already queued a job for: a document writes one entry per line.
QUEUED_FLAG = "hub_erp_auto_reserve_queued"


def auto_reserve_on() -> bool:
	return bool(frappe.db.get_single_value(STOCK_SETTINGS, AUTO_RESERVE_FIELD))


def on_stock_added(doc, method=None) -> None:
	"""Stock Ledger Entry `on_submit`. Queues the job, after the commit, once for the document of the entry."""
	queued = frappe.flags.get(QUEUED_FLAG)
	if queued is None:
		queued = frappe.flags[QUEUED_FLAG] = set()

	voucher = (doc.voucher_type, doc.voucher_no)
	if voucher in queued or stock_in(doc) <= 0:
		return

	queued.add(voucher)
	if not auto_reserve_on():
		return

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
		filters={"voucher_type": voucher_type, "voucher_no": voucher_no},
		fields=[
			"name",
			"item_code",
			"warehouse",
			"voucher_type",
			"voucher_no",
			"voucher_detail_no",
			"actual_qty",
			"qty_after_transaction",
			"is_cancelled",
			"posting_datetime",
			"creation",
		],
	)
	return {(row.item_code, row.warehouse) for row in rows if stock_in(row) > 0}


def stock_in(entry) -> float:
	"""How much stock one Stock Ledger Entry added (less than 0 when it took stock out)."""
	actual_qty = flt(entry.actual_qty)
	if entry.voucher_type != STOCK_RECONCILIATION or actual_qty:
		return actual_qty

	return reco_rise(flt(entry.qty_after_transaction), balance_before(entry))


def reco_rise(balance: float, balance_before: float | None) -> float:
	"""How much a Stock Reconciliation entry with an `actual_qty` of 0 added: its balance less the balance before it.

	`None` before it means the entry is one a cancel has since reversed, so it adds nothing now.
	"""
	if balance_before is None:
		return 0.0

	return balance - balance_before


def balance_before(entry) -> float | None:
	"""The balance of the item in the warehouse just before a Stock Reconciliation entry, read from the ledger.

	For a submitted reconciliation it is the latest earlier entry of another document, as ERPNext's
	`get_previous_sle` reads it. The reverse entry a cancel writes goes back from the balance the reconciliation set,
	which is its own earlier entry for the same line. That earlier entry has none, so it gets `None`.
	"""
	if entry.is_cancelled:
		filters = [
			["voucher_type", "=", entry.voucher_type],
			["voucher_no", "=", entry.voucher_no],
			["voucher_detail_no", "=", entry.voucher_detail_no],
			["item_code", "=", entry.item_code],
			["warehouse", "=", entry.warehouse],
			["creation", "<", entry.creation],
		]
	else:
		filters = [
			["item_code", "=", entry.item_code],
			["warehouse", "=", entry.warehouse],
			["is_cancelled", "=", 0],
			["voucher_no", "!=", entry.voucher_no],
			["posting_datetime", "<=", entry.posting_datetime],
		]

	rows = frappe.get_all(
		STOCK_LEDGER_ENTRY,
		filters=filters,
		fields=["qty_after_transaction"],
		order_by="posting_datetime desc, creation desc",
		limit=1,
	)
	if rows:
		return flt(rows[0].qty_after_transaction)

	return None if entry.is_cancelled else 0.0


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
			if outcome == "reserved":
				note_receipt(name, voucher_type, voucher_no)

			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			log_failure(name, voucher_type, voucher_no, frappe.get_traceback())
			result["failed"].append(name)
			continue

		if outcome == "failed":
			log_failure(name, voucher_type, voucher_no, entry["error"])
			result["failed"].append(name)
		elif outcome == "reserved":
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

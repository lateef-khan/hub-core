# License: MIT
"""Reserves stock for waiting orders by itself when stock comes in, so staff need not click "Reserve stock".

The ERP reserves by itself only when a Sales Order is submitted with stock on hand, or when a Purchase Receipt comes
from a Purchase Order made for the order (Stock Settings > "Auto Reserve Stock for Sales Order on Purchase"). Stock
from any other document reserves nothing. So any Stock Ledger Entry that adds stock to a warehouse asks for a
merged job (`shared/merged_jobs.py`) for its item and warehouse, with the document as the note: a Purchase Receipt,
a Stock Entry receipt or transfer, a Stock Reconciliation, a customer return, and the entry a cancelled Delivery
Note makes. Every one of them writes Stock Ledger Entries, so one hook on that DocType covers them all. A burst of
documents shares one running job and one waiting job, so an import of many documents does not fill the framework's queue.
For a Stock Reconciliation of an item with no batch or serial number the
`actual_qty` of the entry does not tell what came in (0 on submit, the old balance on cancel), so for it the rise of
the balance counts, as the ERP's own `get_stock_reco_qty_shift` works it out: on submit over the balance before, on
cancel over the quantity the reconciliation had set.

For each item and warehouse the job runs "Reserve stock" (`actions.reserve_order`, the code the button uses) as
Administrator, for the works (an order's lines on one fulfillment point) in Back ordered, and with "Allow part
shipments" the partly reserved ones in Ready or With partner, that have a line waiting for that item in that
warehouse. It takes them in queue order, and the ship queue's two choices in
Stock Settings apply as they do for the button. Each order it reserves gets a comment that names every document of the
run that brought the part in, and is committed on its own.

It runs only while the ERP's Stock Settings > "Auto Reserve Stock" is on. The button stays for a company that turns
it off, and for after a priority change. One order that fails is logged in the Error Log and the others go on.
"""

import json

import frappe
from frappe.utils import flt, get_link_to_form

from hub_erp.shared.merged_jobs import run_soon
from hub_erp.shipping.actions import in_queue_order, reserve_order
from hub_erp.shipping.fulfillment_points import POINT_FIELD
from hub_erp.shipping.orders import LINE_STAGE_FIELD, SALES_ORDER, SALES_ORDER_ITEM
from hub_erp.shipping.settings import STOCK_SETTINGS, fill_whole_orders_first, part_shipments_allowed
from hub_erp.shipping.stage import BACK_ORDERED, READY, WITH_PARTNER

AUTO_RESERVE_FIELD = "auto_reserve_stock"
STOCK_LEDGER_ENTRY = "Stock Ledger Entry"
STOCK_RECONCILIATION = "Stock Reconciliation"
STOCK_RECONCILIATION_ITEM = "Stock Reconciliation Item"
SYSTEM_USER = "Administrator"
JOB = "hub_erp.shipping.auto_reserve.reserve_for_stock"
QUEUE = "long"


def auto_reserve_on() -> bool:
	return bool(frappe.db.get_single_value(STOCK_SETTINGS, AUTO_RESERVE_FIELD))


def on_stock_added(doc, method=None) -> None:
	"""Stock Ledger Entry `on_submit`. Asks for the merged job for the item and warehouse of an entry that added stock.
	The job is queued after the commit."""
	if stock_in(doc) <= 0 or not auto_reserve_on():
		return

	run_soon(
		JOB,
		[json.dumps([doc.item_code, doc.warehouse])],
		QUEUE,
		note=json.dumps([doc.voucher_type, doc.voucher_no]),
	)


def stock_in(entry) -> float:
	"""How much stock one Stock Ledger Entry added (less than 0 when it took stock out)."""
	if entry.voucher_type != STOCK_RECONCILIATION or entry.serial_and_batch_bundle:
		return flt(entry.actual_qty)

	return reco_rise(flt(entry.qty_after_transaction), balance_before(entry))


def reco_rise(balance: float, balance_before: float) -> float:
	"""How much a Stock Reconciliation entry of an item with no batch or serial number added: the balance it leaves
	less the balance before it. Its `actual_qty` does not tell: 0 on submit, and on cancel the old balance."""
	return balance - balance_before


def balance_before(entry) -> float:
	"""The balance of the item in the warehouse just before a Stock Reconciliation entry.

	For a submitted reconciliation it is the latest earlier entry of another document, as the ERP's
	`get_previous_sle` reads it. A cancel goes back from the balance the reconciliation set, which is the quantity on
	its line; its entry's own balance is the old one put back.
	"""
	if entry.is_cancelled:
		return flt(frappe.db.get_value(STOCK_RECONCILIATION_ITEM, entry.voucher_detail_no, "qty"))

	rows = frappe.get_all(
		STOCK_LEDGER_ENTRY,
		filters=[
			["item_code", "=", entry.item_code],
			["warehouse", "=", entry.warehouse],
			["is_cancelled", "=", 0],
			["voucher_no", "!=", entry.voucher_no],
			["posting_datetime", "<=", entry.posting_datetime],
		],
		fields=["qty_after_transaction"],
		order_by="posting_datetime desc, creation desc",
		limit=1,
	)
	return flt(rows[0].qty_after_transaction) if rows else 0.0


def waiting_works(wanted: set[tuple[str, str]], part_shipments: bool) -> list[tuple[str, str]]:
	"""The works, as (order, point), in queue order, with a line in a stage that takes stock for the item in the
	warehouse. The line stores its work's stage, so one line answers all three. `reserve_order` checks each line."""
	stages = [BACK_ORDERED, READY, WITH_PARTNER] if part_shipments else [BACK_ORDERED]
	rows = frappe.get_all(
		SALES_ORDER_ITEM,
		filters=[
			["parenttype", "=", SALES_ORDER],
			["docstatus", "=", 1],
			[LINE_STAGE_FIELD, "in", stages],
			["item_code", "in", sorted({item for item, _ in wanted})],
			["warehouse", "in", sorted({warehouse for _, warehouse in wanted})],
		],
		fields=["parent", POINT_FIELD],
	)
	works = list(dict.fromkeys((row.parent, row.get(POINT_FIELD) or "") for row in rows))
	queue = {
		name: place
		for place, name in enumerate(in_queue_order(list(dict.fromkeys(name for name, _ in works))))
	}
	return sorted(works, key=lambda work: queue[work[0]])


def reserve_for_stock(key: str, receipts: list[str]) -> None:
	"""The merged job's work for one item and warehouse. `receipts` are the documents of the run that brought the part
	in. An order that fails is logged and the others go on."""
	if not auto_reserve_on():
		return

	frappe.set_user(SYSTEM_USER)
	wanted = {tuple(json.loads(key))}
	documents = [tuple(json.loads(receipt)) for receipt in receipts]
	whole_orders = fill_whole_orders_first()
	part_shipments = part_shipments_allowed()
	for name, point in waiting_works(wanted, part_shipments):
		try:
			outcome, entry = reserve_order(name, point, None, whole_orders, part_shipments, wanted)
			if outcome == "reserved":
				note_receipts(name, documents)

			frappe.db.commit()
		except Exception:  # noqa: BLE001 - one failing order must not stop the others; the error goes to the Error Log
			frappe.db.rollback()
			log_failure(name, documents, frappe.get_traceback())
			continue

		if outcome == "failed":
			log_failure(name, documents, entry["error"])


def note_receipts(order: str, documents: list[tuple[str, str]]) -> None:
	"""A comment on the order that names the documents whose stock it was reserved after."""
	links = ", ".join(get_link_to_form(voucher_type, voucher_no) for voucher_type, voucher_no in documents)
	frappe.get_doc(SALES_ORDER, order).add_comment("Info", f"Stock reserved after {links} added stock.")


def log_failure(order: str, documents: list[tuple[str, str]], message: str) -> None:
	names = ", ".join(f"{voucher_type} {voucher_no}" for voucher_type, voucher_no in documents)
	frappe.log_error(
		title=f"Auto reserve stock failed for {order}",
		message=f"After {names}.\n\n{message}",
		reference_doctype=SALES_ORDER,
		reference_name=order,
	)

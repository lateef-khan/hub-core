# License: MIT
"""The Short button of the pack flow (`public/js/delivery_note_short.js`): a part ran out halfway through a pick sheet.

Without it the order's reservation stays on stock that is not on the shelf, and ERPNext refuses to recount the bin
until someone unreserves (a Stock Reconciliation is refused while any stock of its items is reserved, and stock cannot
go out below the reserved stock). `mark_short` does, in one request and one transaction:

1. Unreserves the line with ERPNext's own `cancel_stock_reservation_entries`. ERPNext unreserves a whole Stock
   Reservation Entry, never part of one, so the line's whole hold goes, scanned units too. It is asked for the order's
   line (`voucher_detail_no`) alone, so the order's other lines keep their reservation and need no new one.
2. Makes a draft Stock Entry (Material Issue) of the missing units from the line's warehouse, with a remark that names
   the note and the order, marked as made by Short. A stock manager checks the bin and submits it. Nothing here
   submits it. Until it is submitted or deleted, "Reserve stock" and the automatic reserve count its units as not
   there (`held_by_short`), so they cannot be reserved again.
3. Follows Stock Settings > "Ship Queue: Partly Reserved Orders" (`settings.py`). "Ship whole orders only": the draft
   Delivery Note is deleted, so the parts go back to their bins. "Allow part shipments": the note keeps what is
   scanned (a line with none leaves it), and ships it as it is.
4. Works the order's stage out again (`orders.refresh_order`, the ship queue's own rule), so the order is Back
   ordered whenever a line it still has to ship is not reserved. There is no stage of its own for this.

When stock comes in, the automatic reserve (`auto_reserve.py`) reserves the order's missing line again.

The Pick List plug has no Short button: an order with reserved stock cannot have a Pick List, so there is no
reservation to unreserve and no Delivery Note to cut down. That is left for the Pick List finish.
"""

import frappe
from frappe import _
from frappe.utils import flt

from hub_erp.shipping.orders import SALES_ORDER, is_stock_item, refresh_order
from hub_erp.shipping.scan import DELIVERY_NOTE, SCAN_FLAG, SCANNED_FIELD
from hub_erp.shipping.settings import part_shipments_allowed
from hub_erp.shipping.stage import TOLERANCE

# The Button on a Delivery Note Item that starts it (`custom_fields.py`).
SHORT_FIELD = "ship_queue_short"
# The hidden Check on a Stock Entry the button made (`custom_fields.py`).
SHORT_ISSUE_FIELD = "ship_queue_short_issue"
STOCK_ENTRY = "Stock Entry"
STOCK_ENTRY_DETAIL = "Stock Entry Detail"
MATERIAL_ISSUE = "Material Issue"
# What the pick sheet became.
REDUCED = "reduced"
DELETED = "deleted"


@frappe.whitelist(methods=["POST"])
def mark_short(delivery_note: str, line: str, qty: float | None = None) -> dict:
	"""Takes the missing units of one line of a pick sheet off the order."""
	from erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry import (
		cancel_stock_reservation_entries,
	)

	note = frappe.get_doc(DELIVERY_NOTE, delivery_note)
	if note.docstatus != 0 or not note.get(SCAN_FLAG):
		frappe.throw(_("Only a draft pick sheet can have a part marked short."))

	row = next((row for row in note.items if row.name == line), None)
	if row is None or not is_stock_item(row.item_code) or not row.so_detail:
		frappe.throw(_("This line is not a stock line of the pick sheet."))

	missing = flt(row.stock_qty) - flt(row.get(SCANNED_FIELD))
	if missing <= TOLERANCE:
		frappe.throw(
			_("Nothing is short on {0}: all {1:g} are scanned.").format(row.item_code, flt(row.stock_qty))
		)

	short_qty = missing if qty is None else flt(qty)
	if short_qty <= TOLERANCE or short_qty > missing + TOLERANCE:
		frappe.throw(_("Enter a quantity above 0 and up to {0:g} for {1}.").format(missing, row.item_code))

	part_shipments = part_shipments_allowed()

	cancel_stock_reservation_entries(
		SALES_ORDER, row.against_sales_order, voucher_detail_no=row.so_detail, notify=False
	)
	entry = make_material_issue(note, row, short_qty)

	order = row.against_sales_order
	frappe.get_doc(SALES_ORDER, order).add_comment(
		"Info",
		_(
			"{0} is short by {1:g} on Delivery Note {2}. Draft Stock Entry {3} waits for a stock manager."
		).format(row.item_code, short_qty, note.name, entry.name),
	)

	outcome = take_off_note(note, row, short_qty, part_shipments)

	return {
		"outcome": outcome,
		"stock_entry": entry.name,
		"order": order,
		"stage": refresh_order(order, part_shipments),
	}


def take_off_note(note, row, qty: float, part_shipments: bool) -> str:
	"""What the pick sheet becomes once `qty` stock units of the line are short. With part shipments it ships what is
	scanned (or what is still to be scanned): the line goes down by `qty`, and leaves the note when nothing of it is
	left. A note with no stock line left, and any note when only whole orders ship, is deleted. Returns REDUCED or
	DELETED."""
	if part_shipments:
		keep = flt(row.stock_qty) - qty
		if keep > TOLERANCE:
			row.qty = keep / (flt(row.conversion_factor) or 1)
		else:
			note.remove(row)

		if any(is_stock_item(other.item_code) for other in note.items):
			note.save()
			return REDUCED

	frappe.delete_doc(DELIVERY_NOTE, note.name)
	return DELETED


def make_material_issue(note, row, qty: float):
	"""A draft Stock Entry (Material Issue) of `qty` stock units of the line's part from the line's warehouse. A stock
	manager checks the bin and submits it; nothing here submits it."""
	entry = frappe.new_doc(STOCK_ENTRY)
	entry.stock_entry_type = MATERIAL_ISSUE
	entry.set(SHORT_ISSUE_FIELD, 1)
	entry.company = note.company
	entry.remarks = _(
		"Short on Delivery Note {0} for Sales Order {1}: {2:g} of {3:g} {4} scanned, {5:g} missing. "
		"Check the count in {6}, then submit."
	).format(
		note.name,
		row.against_sales_order,
		flt(row.get(SCANNED_FIELD)),
		flt(row.stock_qty),
		row.item_code,
		qty,
		row.warehouse,
	)
	entry.append(
		"items",
		{
			"item_code": row.item_code,
			"s_warehouse": row.warehouse,
			"qty": qty,
			"uom": row.stock_uom,
			"stock_uom": row.stock_uom,
			"conversion_factor": 1,
			"expense_account": frappe.get_cached_value("Company", note.company, "stock_adjustment_account"),
			"cost_center": frappe.get_cached_value("Company", note.company, "cost_center"),
		},
	)
	entry.insert()

	return entry


def held_by_short(keys: set[tuple[str, str]]) -> dict[tuple[str, str], float]:
	"""The stock units on draft Material Issues the button made, per (item, warehouse) of `keys` that has some. They
	are not on the shelf, so nothing may reserve them. Once the issue is submitted they are out of stock; once it is
	deleted they are free again."""
	if not keys:
		return {}

	entries = frappe.get_all(STOCK_ENTRY, filters={"docstatus": 0, SHORT_ISSUE_FIELD: 1}, pluck="name")
	if not entries:
		return {}

	rows = frappe.get_all(
		STOCK_ENTRY_DETAIL,
		filters={
			"parenttype": STOCK_ENTRY,
			"parent": ("in", entries),
			"item_code": ("in", sorted({item for item, _ in keys})),
		},
		fields=["item_code", "s_warehouse", "transfer_qty"],
	)
	held: dict[tuple[str, str], float] = {}
	for row in rows:
		key = (row.item_code, row.s_warehouse)
		if key in keys:
			held[key] = held.get(key, 0) + flt(row.transfer_qty)

	return held

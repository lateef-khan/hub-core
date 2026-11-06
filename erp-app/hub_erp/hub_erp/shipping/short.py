# License: MIT
"""The Short button of the pack flow (`public/js/delivery_note_short.js`): a part ran out halfway through a pick sheet.

Without it the order's reservation stays on stock that is not on the shelf, and ERPNext refuses to recount the bin
until someone unreserves (a Stock Reconciliation is refused while any stock of its items is reserved, and stock cannot
go out below the reserved stock). `mark_short` does, in one request and one transaction:

1. Unreserves the line with ERPNext's own `cancel_stock_reservation_entries`. ERPNext unreserves a whole Stock
   Reservation Entry, never part of one, so the line's whole hold goes, scanned units too. It is asked for the order's
   line (`voucher_detail_no`) alone, so the order's other lines keep their reservation and need no new one. The units
   the note keeps are reserved again in step 3.
2. Makes and submits a Stock Entry (Material Issue) of the missing units from the line's warehouse, with a remark
   that names the note and the order. The count is right at once, so nothing can reserve the missing units again. It
   comes after the unreserve, because ERPNext refuses stock going out below the reserved stock. It is submitted as the
   user, so a user without the Stock Entry submit right is refused and the request changes nothing. If the part was
   only misplaced, a stock count puts it back later.
3. Follows Stock Settings > "Ship Queue: Partly Reserved Orders" (`settings.py`). "Ship whole orders only": the draft
   Delivery Note is deleted, so the parts go back to their bins. "Allow part shipments": the note keeps what is
   scanned (a line with none leaves it), and ships it as it is. The units the line keeps are reserved again for the
   order's line with ERPNext's own reserve, so no other order can take them before the note ships.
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
STOCK_ENTRY = "Stock Entry"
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
			"{0} is short by {1:g} on Delivery Note {2}. Stock Entry {3} took the missing units out of stock."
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
			set_kept_qty(row, keep)
		else:
			note.remove(row)

		if any(is_stock_item(other.item_code) for other in note.items):
			note.save()
			if keep > TOLERANCE:
				reserve_again(row, keep)

			return REDUCED

	frappe.delete_doc(DELIVERY_NOTE, note.name)
	return DELETED


def set_kept_qty(row, keep: float) -> None:
	"""Cuts the line down to `keep` stock units. When they are not a whole number of the line's UOM (19 of a Box of
	12), the line moves to the stock UOM at the same price per unit, so its stock quantity is exactly `keep`."""
	factor = flt(row.conversion_factor) or 1
	packs = keep / factor
	if abs(packs - round(packs)) <= TOLERANCE:
		row.qty = round(packs)
		return

	row.uom = row.stock_uom
	row.conversion_factor = 1
	row.qty = keep
	row.rate = flt(row.rate) / factor
	row.price_list_rate = flt(row.price_list_rate) / factor
	row.rate_with_margin = flt(row.rate_with_margin) / factor
	row.discount_amount = flt(row.discount_amount) / factor
	if row.margin_type == "Amount":
		row.margin_rate_or_amount = flt(row.margin_rate_or_amount) / factor


def reserve_again(row, qty: float) -> None:
	"""Reserves `qty` stock units for the note's line on its Sales Order line again, with ERPNext's own reserve."""
	frappe.get_doc(SALES_ORDER, row.against_sales_order).create_stock_reservation_entries(
		items_details=[
			{
				"sales_order_item": row.so_detail,
				"item_code": row.item_code,
				"warehouse": row.warehouse,
				"qty_to_reserve": qty,
				"conversion_factor": 1,
			}
		],
		notify=False,
	)


def make_material_issue(note, row, qty: float):
	"""A submitted Stock Entry (Material Issue) of `qty` stock units of the line's part from the line's warehouse,
	made and submitted as the user, so ERPNext checks their create and submit rights."""
	entry = frappe.new_doc(STOCK_ENTRY)
	entry.stock_entry_type = MATERIAL_ISSUE
	entry.company = note.company
	entry.remarks = _(
		"Short on Delivery Note {0} for Sales Order {1}: {2:g} of {3:g} {4} scanned, {5:g} missing. "
		"Taken out of {6}."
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
	entry.submit()

	return entry

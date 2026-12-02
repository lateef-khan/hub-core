# License: MIT
"""Fills a PI line's Item from the supplier's part number.

A supplier's PI file holds the supplier's part numbers, not ours. Each row of an Item's Suppliers table (Item
Supplier) names a supplier and that supplier's part number, so a PI line with a part number and no Item takes
the one Item that supplier sells under that number.

When no Item has the number, or more than one does, the line is left with no Item and the save stops with a
message that names the rows: the ERP does not accept a line without an Item, so a person picks it in the row.
"""

import frappe

ITEM_SUPPLIER = "Item Supplier"
PART_NO = "supplier_part_no"


def fill_item_codes(doc) -> None:
	"""Sets `item_code` on each line of `doc` that has a supplier part number and no Item.
	The number is matched without regard to case or the spaces around it."""
	rows = [row for row in doc.get("items") if not row.get("item_code") and _part_no(row)]
	if not rows or not doc.get("supplier"):
		return
	items_by_part_no = _items_by_part_no(doc.supplier, {_part_no(row) for row in rows})
	unmatched = []
	for row in rows:
		items = items_by_part_no.get(_key(_part_no(row)), [])
		if len(items) == 1:
			row.item_code = items[0]
		else:
			unmatched.append(_problem(row, doc.supplier, items))
	if unmatched:
		frappe.throw("<br>".join(unmatched), title=frappe._("Choose the Item"))


def _part_no(row) -> str:
	return (row.get(PART_NO) or "").strip()


def _key(part_no: str) -> str:
	return part_no.lower()


def _items_by_part_no(supplier: str, part_nos: set[str]) -> dict[str, list[str]]:
	"""The Items of `supplier` for each part number (lower case), each Item once, in the order found."""
	found = frappe.get_all(
		ITEM_SUPPLIER,
		filters={"parenttype": "Item", "supplier": supplier, PART_NO: ["in", sorted(part_nos)]},
		fields=["parent", PART_NO],
		order_by="parent asc",
	)
	items: dict[str, list[str]] = {}
	for entry in found:
		matches = items.setdefault(_key(entry[PART_NO].strip()), [])
		if entry["parent"] not in matches:
			matches.append(entry["parent"])
	return items


def _problem(row, supplier: str, items: list[str]) -> str:
	if not items:
		return frappe._(
			"Row {0}: no Item has the part number {1} for supplier {2}. Choose the Item in the row."
		).format(row.idx, frappe.bold(_part_no(row)), supplier)
	return frappe._(
		"Row {0}: more than one Item has the part number {1} for supplier {2} ({3}). Choose the Item in the row."
	).format(row.idx, frappe.bold(_part_no(row)), supplier, ", ".join(items))

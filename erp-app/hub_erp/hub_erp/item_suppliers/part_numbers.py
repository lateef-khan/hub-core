# License: MIT
"""One Item, many suppliers: the Item's `supplier_part_numbers` field holds every supplier part number of
its Item Supplier rows, so Item search finds the Item by any of them (`apply.py` adds the field to the Item's
search fields)."""

SUPPLIER_ITEMS = "supplier_items"
SUPPLIER_PART_NO = "supplier_part_no"
SUPPLIER_PART_NUMBERS = "supplier_part_numbers"
SEPARATOR = ", "


def join_part_numbers(rows) -> str:
	"""The `supplier_part_no` of each Item Supplier row, once each, in row order, joined with ", ".
	A row with no number adds nothing. No numbers give an empty string."""
	numbers = []
	for row in rows or []:
		number = (row.get(SUPPLIER_PART_NO) or "").strip()
		if number and number not in numbers:
			numbers.append(number)
	return SEPARATOR.join(numbers)


def fill_supplier_part_numbers(doc, method=None) -> None:
	"""The `validate` hook of Item: rebuilds `supplier_part_numbers` from the Item Supplier rows."""
	doc.set(SUPPLIER_PART_NUMBERS, join_part_numbers(doc.get(SUPPLIER_ITEMS)))

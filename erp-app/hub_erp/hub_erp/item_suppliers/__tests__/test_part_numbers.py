# License: MIT

from types import SimpleNamespace

from hub_erp.item_suppliers.part_numbers import fill_supplier_part_numbers, join_part_numbers


def supplier_row(supplier, part_no):
	return {"supplier": supplier, "supplier_part_no": part_no}


def item(*rows):
	"""An Item as the validate hook sees it: `get` reads a field, `set` writes one."""
	fields = {"supplier_items": list(rows), "supplier_part_numbers": "stale"}
	return SimpleNamespace(fields=fields, get=fields.get, set=fields.__setitem__)


def test_every_supplier_number_of_the_item_is_listed_in_row_order():
	rows = [supplier_row("A", "DY-123"), supplier_row("B", "X-9")]
	assert join_part_numbers(rows) == "DY-123, X-9"


def test_removing_a_row_removes_its_number_on_save():
	doc = item(supplier_row("A", "DY-123"), supplier_row("B", "X-9"))
	fill_supplier_part_numbers(doc)
	assert doc.fields["supplier_part_numbers"] == "DY-123, X-9"

	doc.fields["supplier_items"].pop()
	fill_supplier_part_numbers(doc)
	assert doc.fields["supplier_part_numbers"] == "DY-123"


def test_a_number_two_suppliers_share_is_listed_once():
	rows = [supplier_row("A", "DY-123"), supplier_row("B", "X-9"), supplier_row("C", " DY-123 ")]
	assert join_part_numbers(rows) == "DY-123, X-9"


def test_a_row_with_no_number_adds_nothing():
	rows = [supplier_row("A", None), supplier_row("B", ""), supplier_row("C", "X-9")]
	assert join_part_numbers(rows) == "X-9"


def test_an_item_with_no_supplier_rows_has_an_empty_field():
	doc = item()
	fill_supplier_part_numbers(doc)
	assert doc.fields["supplier_part_numbers"] == ""

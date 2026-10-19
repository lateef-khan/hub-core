# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.supplier_pi import item_codes as module


class Row(dict):
	__getattr__ = dict.get

	def __setattr__(self, name, value):
		self[name] = value


class Doc(SimpleNamespace):
	def get(self, name, default=None):
		return getattr(self, name, default)


@pytest.fixture
def site():
	"""Item Supplier rows as (Item, supplier, part number); the stand-in for `frappe.get_all` filters like the database."""
	rows = []

	def get_all(doctype, filters, fields, order_by):
		assert doctype == "Item Supplier"
		wanted = {number.lower() for number in filters["supplier_part_no"][1]}
		return sorted(
			(
				{"parent": item, "supplier_part_no": number}
				for item, supplier, number in rows
				if supplier == filters["supplier"] and number.lower() in wanted
			),
			key=lambda row: row["parent"],
		)

	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.side_effect = get_all
		frappe._.side_effect = lambda text: text
		frappe.bold.side_effect = lambda text: f"*{text}*"
		frappe.throw.side_effect = RuntimeError
		yield SimpleNamespace(rows=rows, frappe=frappe)


def quotation(*lines, supplier="Dyaco"):
	return Doc(
		supplier=supplier,
		items=[
			Row(idx=index, item_code=item_code, supplier_part_no=part_no)
			for index, (item_code, part_no) in enumerate(lines, 1)
		],
	)


def test_a_part_number_that_one_item_has_for_the_supplier_fills_the_item(site):
	site.rows += [("BELT-1", "Dyaco", "D-100"), ("MOTOR-2", "Dyaco", "D-200")]
	doc = quotation((None, "D-100"), (None, "D-200"))
	module.fill_item_codes(doc)
	assert [row.item_code for row in doc.items] == ["BELT-1", "MOTOR-2"]


def test_the_number_is_matched_without_regard_to_case_or_the_spaces_around_it(site):
	site.rows.append(("BELT-1", "Dyaco", "D-100"))
	doc = quotation((None, "  d-100 "))
	module.fill_item_codes(doc)
	assert doc.items[0].item_code == "BELT-1"


def test_another_suppliers_number_does_not_match(site):
	site.rows.append(("BELT-1", "Other Co", "D-100"))
	with pytest.raises(RuntimeError):
		module.fill_item_codes(quotation((None, "D-100")))
	assert "no Item has the part number" in site.frappe.throw.call_args.args[0]


def test_two_items_with_the_same_number_leave_the_line_empty_and_name_both(site):
	site.rows += [("BELT-1", "Dyaco", "D-100"), ("BELT-2", "Dyaco", "D-100")]
	doc = quotation((None, "D-100"))
	with pytest.raises(RuntimeError):
		module.fill_item_codes(doc)
	assert doc.items[0].item_code is None
	assert "BELT-1, BELT-2" in site.frappe.throw.call_args.args[0]


def test_one_item_with_two_rows_for_the_same_number_is_still_one_match(site):
	site.rows += [("BELT-1", "Dyaco", "D-100"), ("BELT-1", "Dyaco", "d-100")]
	doc = quotation((None, "D-100"))
	module.fill_item_codes(doc)
	assert doc.items[0].item_code == "BELT-1"


def test_every_unmatched_row_is_in_the_one_message_and_the_matched_ones_are_filled(site):
	site.rows.append(("BELT-1", "Dyaco", "D-100"))
	doc = quotation((None, "D-100"), (None, "X-1"), (None, "X-2"))
	with pytest.raises(RuntimeError):
		module.fill_item_codes(doc)
	message = site.frappe.throw.call_args.args[0]
	assert "Row 2" in message
	assert "Row 3" in message
	assert doc.items[0].item_code == "BELT-1"


def test_a_line_that_has_an_item_or_no_number_is_left_alone(site):
	doc = quotation(("MOTOR-2", "D-100"), (None, ""), (None, None))
	module.fill_item_codes(doc)
	site.frappe.get_all.assert_not_called()
	assert [row.item_code for row in doc.items] == ["MOTOR-2", None, None]

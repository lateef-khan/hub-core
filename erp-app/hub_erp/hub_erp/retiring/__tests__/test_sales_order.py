# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.retiring import sales_order as module


def line(
	idx, item_code, qty, warehouse="Shelf A", stock_qty=None, conversion_factor=1, drop_ship=0, delivered=0
):
	return SimpleNamespace(
		idx=idx,
		item_code=item_code,
		warehouse=warehouse,
		qty=qty,
		delivered_qty=delivered,
		stock_qty=qty * conversion_factor if stock_qty is None else stock_qty,
		conversion_factor=conversion_factor,
		delivered_by_supplier=drop_ship,
	)


def order(*lines, before=None):
	fields = {"items": list(lines)}
	return SimpleNamespace(
		get=lambda name, default=None: fields.get(name, default), get_doc_before_save=lambda: before
	)


@pytest.fixture
def site():
	"""A site where P1 is a retiring stock part with 10 on hand and 4 reserved by other orders (6 free) on
	Shelf A, and P2 is an ordinary part with nothing on hand."""
	state = SimpleNamespace(
		items={
			"P1": {"is_purchase_item": 0, "is_stock_item": 1},
			"P2": {"is_purchase_item": 1, "is_stock_item": 1},
		},
		bins=[SimpleNamespace(item_code="P1", warehouse="Shelf A", actual_qty=10, reserved_qty=4)],
	)

	def get_all(doctype, filters=None, **_kwargs):
		if doctype == "Item":
			return [
				name
				for name, flags in state.items.items()
				if name in filters["name"][1]
				and flags["is_purchase_item"] == filters["is_purchase_item"]
				and flags["is_stock_item"] == filters["is_stock_item"]
			]
		return [row for row in state.bins if row.item_code in filters["item_code"][1]]

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
	):
		frappe.get_all.side_effect = get_all
		frappe.bold.side_effect = lambda text: f"<b>{text}</b>"
		frappe.throw.side_effect = RuntimeError
		state.frappe = frappe
		yield state


def refused(site, doc):
	with pytest.raises(RuntimeError):
		module.refuse_retiring_parts_beyond_stock(doc)
	return site.frappe.throw.call_args.args[0]


def test_an_order_within_the_free_stock_of_a_retiring_part_passes(site):
	module.refuse_retiring_parts_beyond_stock(order(line(1, "P1", 6)))
	site.frappe.throw.assert_not_called()


def test_an_order_past_the_free_stock_names_the_part_the_rows_and_what_is_free(site):
	# 10 on hand - 4 reserved = 6 free, and the line asks for 7.
	message = refused(site, order(line(1, "P2", 99), line(2, "P1", 7)))
	assert message == (
		"<b>P1</b> is a retiring part (Allow Purchase is off) and cannot be ordered beyond its stock. "
		"Row 2: 7 ordered, 6 available in Shelf A."
	)


def test_two_lines_that_fit_alone_but_not_together_are_refused(site):
	assert "Row 1, 2: 8 ordered, 6 available" in refused(site, order(line(1, "P1", 4), line(2, "P1", 4)))


def test_the_stock_is_counted_in_the_stock_uom(site):
	# 2 boxes of 3 are 6 pieces: fits. 3 boxes of 3 are 9: does not.
	module.refuse_retiring_parts_beyond_stock(order(line(1, "P1", 2, conversion_factor=3)))
	assert "9 ordered" in refused(site, order(line(1, "P1", 3, conversion_factor=3)))


def test_the_stock_of_another_warehouse_is_not_free_for_the_line(site):
	assert "0 available in Shelf B" in refused(site, order(line(1, "P1", 1, warehouse="Shelf B")))


def test_an_ordinary_part_is_never_refused_even_with_no_stock(site):
	module.refuse_retiring_parts_beyond_stock(order(line(1, "P2", 50)))
	site.frappe.throw.assert_not_called()


def test_a_drop_shipped_line_takes_no_stock(site):
	module.refuse_retiring_parts_beyond_stock(order(line(1, "P1", 50, drop_ship=1)))
	site.frappe.throw.assert_not_called()


def test_a_line_with_no_warehouse_takes_no_stock(site):
	module.refuse_retiring_parts_beyond_stock(order(line(1, "P1", 50, warehouse=None)))
	site.frappe.throw.assert_not_called()


def test_a_fraction_of_a_unit_is_shown_as_it_is(site):
	assert "2.5 ordered, 0 available in Shelf B" in refused(
		site, order(line(1, "P1", 2.5, warehouse="Shelf B"))
	)


@pytest.fixture
def submitted(site):
	"""The site, where a submitted order already reserves 3 of the 4 + 3 = 7 reserved P1: 10 - 7 = 3 free, so
	the order may hold 3 + 3 = 6."""
	site.bins[0].reserved_qty = 7
	return order(line(1, "P1", 3))


def updated(site, doc):
	with pytest.raises(RuntimeError):
		module.refuse_added_retiring_parts_beyond_stock(doc)
	return site.frappe.throw.call_args.args[0]


def test_update_items_may_raise_a_line_up_to_the_free_stock(site, submitted):
	module.refuse_added_retiring_parts_beyond_stock(order(line(1, "P1", 6), before=submitted))
	site.frappe.throw.assert_not_called()


def test_update_items_refuses_a_line_raised_past_the_free_stock(site, submitted):
	message = updated(site, order(line(1, "P1", 7), before=submitted))
	assert "Row 1: 7 ordered, 6 available in Shelf A." in message


def test_update_items_refuses_a_new_row_past_the_free_stock(site, submitted):
	message = updated(site, order(line(1, "P1", 3), line(2, "P1", 4), before=submitted))
	assert "Row 1, 2: 7 ordered, 6 available in Shelf A." in message


def test_update_items_passes_a_lowered_or_unchanged_line_when_the_stock_is_oversold(site, submitted):
	# 2 on hand - 7 reserved: nothing is free, but the order keeps what it holds.
	site.bins[0].actual_qty = 2
	module.refuse_added_retiring_parts_beyond_stock(order(line(1, "P1", 3), before=submitted))
	module.refuse_added_retiring_parts_beyond_stock(order(line(1, "P1", 2), before=submitted))
	site.frappe.throw.assert_not_called()


def test_update_items_counts_only_what_is_not_yet_delivered(site):
	# 2 of the 5 are delivered: the order reserves 3 of the 4 + 3 = 7, and 3 are free. 9 - 2 = 7 > 6.
	site.bins[0].reserved_qty = 7
	before = order(line(1, "P1", 5, delivered=2))
	module.refuse_added_retiring_parts_beyond_stock(order(line(1, "P1", 8, delivered=2), before=before))
	assert "7 ordered, 6 available" in updated(site, order(line(1, "P1", 9, delivered=2), before=before))

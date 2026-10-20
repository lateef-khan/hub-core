# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.retiring import sales_order as module


def line(
	idx, item_code, qty, warehouse="Shelf A", stock_qty=None, conversion_factor=1, drop_ship=0, delivered=0
):
	return SimpleNamespace(
		name=None,
		idx=idx,
		item_code=item_code,
		warehouse=warehouse,
		qty=qty,
		delivered_qty=delivered,
		stock_qty=qty * conversion_factor if stock_qty is None else stock_qty,
		conversion_factor=conversion_factor,
		delivered_by_supplier=drop_ship,
	)


def order(*lines, name="SO-MINE", packed_items=()):
	fields = {"items": list(lines), "packed_items": list(packed_items)}
	return SimpleNamespace(name=name, get=lambda field, default=None: fields.get(field, default))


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
		order_rows=[],
		packed_rows=[],
		order_status={},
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
		if doctype == "Sales Order Item" and "name" in filters:
			return [
				row
				for row in state.order_rows
				if row.name in filters["name"][1]
				and row.delivered_by_supplier == filters["delivered_by_supplier"]
			]
		if doctype == "Packed Item":
			return [
				row
				for row in state.packed_rows
				if row.parent != filters["parent"][1]
				and row.item_code in filters["item_code"][1]
				and row.warehouse in filters["warehouse"][1]
			]
		if doctype == "Sales Order Item":
			return [
				row
				for row in state.order_rows
				if row.parent != filters["parent"][1]
				and row.item_code in filters["item_code"][1]
				and row.warehouse in filters["warehouse"][1]
				and row.delivered_by_supplier == filters["delivered_by_supplier"]
			]
		if doctype == "Sales Order":
			return [
				name for name in filters["name"][1] if state.order_status[name] not in filters["status"][1]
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


def test_the_orders_own_product_bundle_is_counted_against_its_lines_on_save(site):
	# 10 on hand, 0 reserved. The order packs 4 P1 in 2 of bundle B, so a direct line of 8 (4 + 8 = 12) is
	# refused: 10 - 4 = 6 are left for it.
	site.bins[0].reserved_qty = 0
	bundle = line(1, "B", 2)
	bundle.name = "SO-MINE-1"
	packed = SimpleNamespace(
		parent="SO-MINE",
		parent_item="B",
		parent_detail_docname="SO-MINE-1",
		item_code="P1",
		warehouse="Shelf A",
		qty=4,
	)
	module.refuse_retiring_parts_beyond_stock(order(bundle, line(2, "P1", 6), packed_items=[packed]))
	message = refused(site, order(bundle, line(2, "P1", 8), packed_items=[packed]))
	assert "Row 2: 8 ordered, 6 available in Shelf A." in message


def saved_row(parent, qty, delivered=0, drop_ship=0, item_code="P1", name=None):
	return SimpleNamespace(
		name=name,
		parent=parent,
		item_code=item_code,
		warehouse="Shelf A",
		qty=qty,
		delivered_qty=delivered,
		conversion_factor=1,
		delivered_by_supplier=drop_ship,
	)


@pytest.fixture
def submitted(site):
	"""The site, where SO-MINE reserves 3 P1 of the Bin's 4 + 3 = 7 reserved: 10 - 7 = 3 free, so SO-MINE may
	hold 3 + 3 = 6. SO-OTHER reserves the other 4. A closed order and a drop-shipped line reserve nothing.
	Update Items has written SO-MINE's new rows when the hook runs, but not yet the Bin."""
	site.bins[0].reserved_qty = 7
	site.order_status = {"SO-OTHER": "To Deliver and Bill", "SO-CLOSED": "Closed"}

	def update(*lines):
		site.order_rows = [
			saved_row("SO-OTHER", 4),
			saved_row("SO-CLOSED", 9),
			*(saved_row("SO-MINE", row.qty, row.delivered_qty) for row in lines),
		]
		module.refuse_added_retiring_parts_beyond_stock(order(*lines))

	return update


def updated(site, update, *lines):
	with pytest.raises(RuntimeError):
		update(*lines)
	return site.frappe.throw.call_args.args[0]


def test_update_items_may_raise_a_line_up_to_the_free_stock(site, submitted):
	submitted(line(1, "P1", 6))
	site.frappe.throw.assert_not_called()


def test_update_items_refuses_a_line_raised_past_the_free_stock(site, submitted):
	message = updated(site, submitted, line(1, "P1", 7))
	assert "Row 1: 7 ordered, 6 available in Shelf A." in message


def test_update_items_refuses_a_new_row_past_the_free_stock(site, submitted):
	message = updated(site, submitted, line(1, "P1", 3), line(2, "P1", 4))
	assert "Row 1, 2: 7 ordered, 6 available in Shelf A." in message


def test_update_items_passes_a_lowered_or_unchanged_line_when_the_stock_is_oversold(site, submitted):
	# 2 on hand - 7 reserved: nothing is free, but the order keeps what it holds.
	site.bins[0].actual_qty = 2
	submitted(line(1, "P1", 3))
	submitted(line(1, "P1", 2))
	site.frappe.throw.assert_not_called()


def test_update_items_counts_only_what_is_not_yet_delivered(site, submitted):
	# SO-OTHER has 6, 2 of them delivered: it still reserves 4, so SO-MINE may hold 6. 9 - 2 = 7 > 6.
	site.order_status["SO-OTHER"] = "To Deliver and Bill"

	def update(*lines):
		site.order_rows = [
			saved_row("SO-OTHER", 6, delivered=2),
			*(saved_row("SO-MINE", r.qty) for r in lines),
		]
		module.refuse_added_retiring_parts_beyond_stock(order(*lines))

	update(line(1, "P1", 8, delivered=2))
	assert "7 ordered, 6 available" in updated(site, update, line(1, "P1", 9, delivered=2))


def test_update_items_counts_the_parts_of_another_orders_product_bundle(site):
	# 10 on hand. SO-OTHER holds 2 of bundle B, each with 2 P1: the Bin reserves 4, and SO-MINE reserves
	# nothing, so 6 are free. A bundle line half delivered, or a drop-shipped one, would reserve less.
	site.order_status = {"SO-OTHER": "To Deliver and Bill"}
	site.packed_rows = [
		SimpleNamespace(
			parent="SO-OTHER",
			parent_item="B",
			parent_detail_docname="SO-OTHER-1",
			item_code="P1",
			warehouse="Shelf A",
			qty=4,
		)
	]

	def update(*lines):
		site.order_rows = [
			saved_row("SO-OTHER", 2, item_code="B", name="SO-OTHER-1"),
			*(saved_row("SO-MINE", r.qty) for r in lines),
		]
		module.refuse_added_retiring_parts_beyond_stock(order(*lines))

	update(line(1, "P1", 6))
	assert "7 ordered, 6 available" in updated(site, update, line(1, "P1", 7))


def test_update_items_counts_the_orders_own_product_bundle_against_its_lines(site):
	# 10 on hand. SO-MINE packs 4 P1 in 2 of bundle B, and has a direct line of 2: the Bin reserves 6, and no
	# other order reserves P1. The direct line may take 10 - 4 = 6, so 8 (4 + 8 = 12) is refused.
	site.bins[0].reserved_qty = 6
	bundle = line(1, "B", 2)
	bundle.name = "SO-MINE-1"
	packed = SimpleNamespace(
		parent="SO-MINE",
		parent_item="B",
		parent_detail_docname="SO-MINE-1",
		item_code="P1",
		warehouse="Shelf A",
		qty=4,
	)

	def update(direct):
		site.order_rows = [saved_row("SO-MINE", direct.qty)]
		module.refuse_added_retiring_parts_beyond_stock(order(bundle, direct, packed_items=[packed]))

	update(line(2, "P1", 6))
	assert "Row 2: 8 ordered, 6 available in Shelf A." in updated(site, update, line(2, "P1", 8))

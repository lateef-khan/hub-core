# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ordering import drafts as module
from hub_erp.ordering.types.order_line import OrderLine
from hub_erp.ordering.types.order_part import OrderPart
from hub_erp.usage.types.stock_warehouse import StockWarehouse

STOCK = StockWarehouse("Stores - TC", "Acme", 2, 7)
INSIDE = ["Stores - TC", "Shelf A"]


class Row(dict):
	"""What `frappe.get_all` returns: a dict whose keys are also attributes."""

	__getattr__ = dict.get


def line(item_code, supplier, quantity=60):
	return OrderLine(OrderPart(item_code, supplier, "Shelf A", 60, 60, 0, False), quantity, -10)


def row(name, item_code, qty=60):
	return SimpleNamespace(name=name, item_code=item_code, qty=qty)


@pytest.fixture
def site():
	"""A Material Request with a row each for P1 (Dyaco) and P2 (Acme). Dyaco has no open draft."""
	request = SimpleNamespace(name="MAT-1", items=[row("MAT-1-1", "P1"), row("MAT-1-2", "P2")])
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "create_material_request", return_value=[request]) as create,
		mock.patch.object(module, "make_purchase_orders_by_supplier") as by_supplier,
		mock.patch.object(module, "make_purchase_order") as into_draft,
	):
		frappe.get_all.side_effect = lambda doctype, **kwargs: (
			[Row(name=item, item_name=item, stock_uom="Nos") for item in ("P1", "P2")]
			if doctype == "Item"
			else INSIDE
			if doctype == "Warehouse"
			else []
		)
		frappe._dict = dict
		frappe.throw.side_effect = RuntimeError
		by_supplier.return_value = ["PO-1", "PO-2"]
		yield SimpleNamespace(
			frappe=frappe, request=request, create=create, by_supplier=by_supplier, into_draft=into_draft
		)


def open_draft(site, **drafts):
	site.frappe.get_all.side_effect = lambda doctype, **kwargs: (
		[Row(name=name, supplier=supplier) for supplier, name in drafts.items()]
		if doctype == "Purchase Order"
		else INSIDE
		if doctype == "Warehouse"
		else [Row(name=item, item_name=item, stock_uom="Nos") for item in ("P1", "P2")]
	)


def test_suppliers_without_an_open_draft_get_one_new_draft_each_from_erpnexts_own_function(site):
	requests, orders, _ = module.make_draft_orders(
		"Group A", STOCK, [line("P1", "Dyaco"), line("P2", "Acme Ltd")]
	)
	assert (requests, orders) == (["MAT-1"], ["PO-1", "PO-2"])
	assert site.by_supplier.call_args.args == (
		"MAT-1",
		[
			{"material_request_item": "MAT-1-1", "item_code": "P1", "qty": 60, "supplier": "Dyaco"},
			{"material_request_item": "MAT-1-2", "item_code": "P2", "qty": 60, "supplier": "Acme Ltd"},
		],
	)
	site.into_draft.assert_not_called()


def test_a_supplier_with_an_open_draft_gets_its_lines_added_to_that_draft(site):
	open_draft(site, Dyaco="PO-OPEN")
	draft = site.into_draft.return_value
	draft.name = "PO-OPEN"
	site.by_supplier.return_value = ["PO-2"]
	_, orders, _ = module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco"), line("P2", "Acme Ltd")])
	assert sorted(orders) == ["PO-2", "PO-OPEN"]
	assert site.by_supplier.call_args.args[1] == [
		{"material_request_item": "MAT-1-2", "item_code": "P2", "qty": 60, "supplier": "Acme Ltd"}
	]
	args = site.into_draft.call_args
	assert args.args == ("MAT-1",)
	assert args.kwargs["args"] == {"supplier": "Dyaco", "filtered_children": ["MAT-1-1"]}
	draft.save.assert_called_once_with()


def test_every_draft_that_got_lines_gets_the_group_of_the_run(site):
	module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco"), line("P2", "Acme Ltd")])
	assert [call.args for call in site.frappe.db.set_value.call_args_list] == [
		("Purchase Order", "PO-1", "supplier_group", "Group A"),
		("Purchase Order", "PO-2", "supplier_group", "Group A"),
	]


def test_the_material_request_carries_the_quantity_and_the_shelf_of_each_line(site):
	module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco", quantity=70), line("P2", "Dyaco")])
	(company_items,) = site.create.call_args.args[0]["Purchase"].items()
	company, items = company_items
	assert company == "Acme"
	assert (items[0]["item_code"], items[0]["reorder_qty"], items[0]["warehouse"]) == ("P1", 70, "Shelf A")


def test_no_material_request_from_erpnext_is_an_error_that_carries_erpnexts_reason(site):
	site.create.return_value = []
	site.frappe.db.get_value.return_value = "Traceback (most recent call last):\n  ...\nfrappe.exceptions.ValidationError: Row 1: Item P1 is disabled\n"
	with pytest.raises(RuntimeError):
		module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco")])
	site.by_supplier.assert_not_called()
	(message,) = site.frappe.throw.call_args.args
	assert message == (
		"ERPNext could not make the Material Request: "
		"frappe.exceptions.ValidationError: Row 1: Item P1 is disabled"
	)


def draft_with(site, *rows, name="PO-OPEN"):
	"""An open draft of Dyaco that holds `rows`. `frappe.get_doc` gives it, and a Material Request by name."""
	draft = SimpleNamespace(name=name, items=list(rows), save=mock.Mock())
	open_draft(site, Dyaco=name)
	site.requests = {}
	site.frappe.get_doc.side_effect = lambda doctype, docname: (
		draft if doctype == "Purchase Order" else site.requests[docname]
	)
	site.frappe.db.get_value.side_effect = lambda doctype, *args, **kwargs: (
		"MAT-OLD" if doctype == "Material Request Item" else False
	)
	return draft


def po_row(item_code, qty, material_request_item=None, conversion_factor=1.0, warehouse="Shelf A"):
	return SimpleNamespace(
		item_code=item_code,
		qty=qty,
		warehouse=warehouse,
		uom="Nos",
		conversion_factor=conversion_factor,
		material_request_item=material_request_item,
	)


def request_line(name, qty):
	return SimpleNamespace(name=name, item_code="P1", qty=qty, stock_qty=qty, conversion_factor=1.0)


def test_a_part_the_open_draft_holds_grows_its_row_and_makes_no_second_one_and_no_request(site):
	held = po_row("P1", 30)
	draft = draft_with(site, held)
	requests, orders, _ = module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco", quantity=70)])
	assert (requests, orders) == ([], ["PO-OPEN"])
	assert held.qty == 100
	assert draft.items == [held]
	draft.save.assert_called_once_with()
	site.create.assert_not_called()
	site.into_draft.assert_not_called()
	site.by_supplier.assert_not_called()


def test_the_extra_quantity_is_counted_in_the_uom_of_the_row(site):
	held = po_row("P1", 2, conversion_factor=10.0)
	draft_with(site, held)
	site.frappe.db.get_value.side_effect = lambda *args, **kwargs: True
	module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco", quantity=25)])
	assert held.qty == 5


def test_a_row_made_from_a_request_line_raises_that_line_by_the_same_quantity(site):
	held = po_row("P1", 60.0, material_request_item="MAT-OLD-1")
	draft_with(site, held)
	old_line = request_line("MAT-OLD-1", 60.0)
	old = SimpleNamespace(
		doctype="Material Request",
		name="MAT-OLD",
		items=[old_line],
		flags=SimpleNamespace(),
		save=mock.Mock(),
		_update_percent_field=mock.Mock(),
		update_requested_qty=mock.Mock(),
		add_comment=mock.Mock(),
	)
	site.requests["MAT-OLD"] = old
	module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco", quantity=80)])
	assert (held.qty, old_line.qty, old_line.stock_qty) == (140, 140, 140)
	assert old.flags.ignore_validate_update_after_submit is True
	old.save.assert_called_once_with()
	assert old._update_percent_field.call_args.args[0]["name"] == "MAT-OLD"
	old.update_requested_qty.assert_called_once_with(["MAT-OLD-1"])
	assert old.add_comment.call_args.args[0] == "Comment"
	assert old.add_comment.call_args.args[1] == (
		"The ordering job raised the line of P1 from 60.0 to 140.0 to match the draft Purchase Order PO-OPEN."
	)


def test_a_row_whose_uom_was_changed_raises_its_request_line_by_the_stock_quantity(site):
	# The row was mapped in Nos, then changed to Box (10 Nos) by hand: 3 Box are 30 Nos of stock.
	held = po_row("P1", 6.0, material_request_item="MAT-OLD-1", conversion_factor=10.0)
	draft_with(site, held)
	old_line = request_line("MAT-OLD-1", 60.0)
	site.requests["MAT-OLD"] = SimpleNamespace(
		doctype="Material Request",
		name="MAT-OLD",
		items=[old_line],
		flags=SimpleNamespace(),
		save=mock.Mock(),
		_update_percent_field=mock.Mock(),
		update_requested_qty=mock.Mock(),
		add_comment=mock.Mock(),
	)
	site.frappe.db.get_value.side_effect = lambda doctype, *args, **kwargs: (
		"MAT-OLD" if doctype == "Material Request Item" else True
	)
	module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco", quantity=25)])
	assert (held.qty, old_line.qty, old_line.stock_qty) == (9.0, 90.0, 90.0)


def test_a_row_typed_by_hand_grows_without_touching_a_request(site):
	held = po_row("P1", 30)
	draft_with(site, held)
	module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco", quantity=60)])
	assert held.qty == 90
	assert site.requests == {}


def test_a_part_the_draft_holds_only_outside_the_stock_warehouse_is_skipped_and_logged(site):
	held = po_row("P1", 30, warehouse="Transit - TC")
	draft = draft_with(site, held)
	site.into_draft.return_value = draft
	site.request.items = [row("MAT-1-2", "P2")]
	_, orders, ordered = module.make_draft_orders(
		"Group A", STOCK, [line("P1", "Dyaco", quantity=60), line("P2", "Dyaco")]
	)
	assert (orders, ordered) == (["PO-OPEN"], 1)
	assert held.qty == 30
	(company_items,) = site.create.call_args.args[0]["Purchase"].items()
	assert [item["item_code"] for item in company_items[1]] == ["P2"]
	(tree,) = [call for call in site.frappe.get_all.call_args_list if call.args == ("Warehouse",)]
	assert tree.kwargs["filters"] == {"lft": [">=", 2], "rgt": ["<=", 7]}
	log = site.frappe.log_error.call_args.kwargs
	assert (log["reference_doctype"], log["reference_name"]) == ("Purchase Order", "PO-OPEN")
	assert log["message"] == (
		"The draft Purchase Order PO-OPEN holds P1 in the warehouse Transit - TC, which is not inside the stock "
		"warehouse Stores - TC. The ordering job does not count that row as on the way, so it did not grow it or "
		"add a second row. P1 was skipped for this run. Move the row into Stores - TC, or send the draft."
	)


def test_a_part_the_draft_does_not_hold_is_still_added_as_a_new_row_beside_a_grown_one(site):
	held = po_row("P1", 30)
	draft = draft_with(site, held)
	site.into_draft.return_value = draft
	# Only the part the draft does not hold is in the new Material Request.
	site.request.items = [row("MAT-1-2", "P2")]
	_, orders, _ = module.make_draft_orders(
		"Group A", STOCK, [line("P1", "Dyaco", quantity=60), line("P2", "Dyaco")]
	)
	assert orders == ["PO-OPEN"]
	assert held.qty == 90
	(company_items,) = site.create.call_args.args[0]["Purchase"].items()
	assert [item["item_code"] for item in company_items[1]] == ["P2"]
	assert site.into_draft.call_args.kwargs["args"]["filtered_children"] == ["MAT-1-2"]
	draft.save.assert_called_once_with()


def test_a_draft_whose_only_part_was_skipped_is_left_as_it_is(site):
	draft = draft_with(site, po_row("P1", 30, warehouse="Transit - TC"))
	requests, orders, ordered = module.make_draft_orders("Group A", STOCK, [line("P1", "Dyaco")])
	assert (requests, orders, ordered) == ([], [], 0)
	draft.save.assert_not_called()
	site.create.assert_not_called()
	site.frappe.db.set_value.assert_not_called()

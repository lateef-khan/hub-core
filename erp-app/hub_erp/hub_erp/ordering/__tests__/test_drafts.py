# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ordering import drafts as module
from hub_erp.ordering.types.order_line import OrderLine
from hub_erp.ordering.types.order_part import OrderPart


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
		else [Row(name=item, item_name=item, stock_uom="Nos") for item in ("P1", "P2")]
	)


def test_suppliers_without_an_open_draft_get_one_new_draft_each_from_erpnexts_own_function(site):
	requests, orders = module.make_draft_orders(
		"Group A", "Acme", [line("P1", "Dyaco"), line("P2", "Acme Ltd")]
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
	_, orders = module.make_draft_orders("Group A", "Acme", [line("P1", "Dyaco"), line("P2", "Acme Ltd")])
	assert sorted(orders) == ["PO-2", "PO-OPEN"]
	assert site.by_supplier.call_args.args[1] == [
		{"material_request_item": "MAT-1-2", "item_code": "P2", "qty": 60, "supplier": "Acme Ltd"}
	]
	args = site.into_draft.call_args
	assert args.args == ("MAT-1",)
	assert args.kwargs["args"] == {"supplier": "Dyaco", "filtered_children": ["MAT-1-1"]}
	draft.save.assert_called_once_with()


def test_every_draft_that_got_lines_gets_the_group_of_the_run(site):
	module.make_draft_orders("Group A", "Acme", [line("P1", "Dyaco"), line("P2", "Acme Ltd")])
	assert [call.args for call in site.frappe.db.set_value.call_args_list] == [
		("Purchase Order", "PO-1", "supplier_group", "Group A"),
		("Purchase Order", "PO-2", "supplier_group", "Group A"),
	]


def test_the_material_request_carries_the_quantity_and_the_shelf_of_each_line(site):
	module.make_draft_orders("Group A", "Acme", [line("P1", "Dyaco", quantity=70), line("P2", "Dyaco")])
	(company_items,) = site.create.call_args.args[0]["Purchase"].items()
	company, items = company_items
	assert company == "Acme"
	assert (items[0]["item_code"], items[0]["reorder_qty"], items[0]["warehouse"]) == ("P1", 70, "Shelf A")


def test_no_material_request_from_erpnext_is_an_error_that_carries_erpnexts_reason(site):
	site.create.return_value = []
	site.frappe.db.get_value.return_value = (
		"Traceback (most recent call last):\n  ...\nfrappe.exceptions.ValidationError: Row 1: Item P1 is disabled\n"
	)
	with pytest.raises(RuntimeError):
		module.make_draft_orders("Group A", "Acme", [line("P1", "Dyaco")])
	site.by_supplier.assert_not_called()
	(message,) = site.frappe.throw.call_args.args
	assert message == (
		"ERPNext could not make the Material Request: "
		"frappe.exceptions.ValidationError: Row 1: Item P1 is disabled"
	)

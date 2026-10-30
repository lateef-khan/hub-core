# License: MIT

import json
import sys
from unittest import mock

import pytest

from hub_erp.shipping import actions as module


class Row(dict):
	__getattr__ = dict.get


class Refused(Exception):
	"""Stands in for frappe.ValidationError, which ERPNext raises when it refuses a document."""


@pytest.fixture
def site():
	"""Three orders. SO-2 has priority, so the queue takes it first whatever was ticked first."""
	state = {
		"orders": [
			Row(name="SO-1", ship_priority=0, delivery_date="2026-10-20"),
			Row(name="SO-2", ship_priority=1, delivery_date="2026-10-29"),
			Row(name="SO-3", ship_priority=0, delivery_date="2026-10-25"),
		],
		"stages": {"SO-1": "Ready", "SO-2": "Ready", "SO-3": "Back ordered"},
	}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "refresh_order", side_effect=lambda name: state["stages"][name]),
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "SERVICE"),
	):
		frappe.ValidationError = Refused
		frappe.parse_json = json.loads
		frappe.get_all.side_effect = lambda doctype, **kwargs: (
			[row for row in state["orders"] if row.name in kwargs["filters"]["name"][1]]
			if doctype == "Sales Order"
			else ["SO-1-line-1"]
		)
		yield frappe, state


@pytest.fixture
def erpnext():
	"""ERPNext's own mappers, as the actions import them."""
	selling = mock.MagicMock()
	reservation = mock.MagicMock()
	with mock.patch.dict(
		sys.modules,
		{
			"erpnext.selling.doctype.sales_order.sales_order": selling,
			"erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry": reservation,
		},
	):
		yield selling, reservation


def delivery_note(order):
	note = mock.Mock(
		items=[
			Row(item_code="BOLT", so_detail=f"{order}-line-1", idx=1),
			Row(item_code="NUT", so_detail=f"{order}-line-2", idx=2),
			Row(item_code="SERVICE", so_detail=f"{order}-line-3", idx=3),
		]
	)
	note.name = f"DN-{order}"
	return note


def test_pick_sheets_are_made_for_ready_orders_in_queue_order(site, erpnext):
	_frappe, _state = site
	selling, _reservation = erpnext
	selling.make_delivery_note.side_effect = lambda name, kwargs: delivery_note(name)
	result = module.make_pick_sheets('["SO-1", "SO-3", "SO-2"]')
	assert result["delivery_notes"] == ["DN-SO-2", "DN-SO-1"]
	assert result["skipped"] == [{"order": "SO-3", "stage": "Back ordered", "reason": ""}]
	assert selling.make_delivery_note.call_args.kwargs == {"kwargs": {"for_reserved_stock": 1}}


def test_a_pick_sheet_carries_only_reserved_stock_and_the_non_stock_lines(site, erpnext):
	_frappe, _state = site
	selling, _reservation = erpnext
	note = delivery_note("SO-1")
	selling.make_delivery_note.return_value = note
	module.make_pick_sheets(["SO-1"])
	# Only SO-1-line-1 is reserved; NUT has nothing reserved, and SERVICE is not a stock item.
	assert [(row.item_code, row.idx) for row in note.items] == [("BOLT", 1), ("SERVICE", 2)]
	note.insert.assert_called_once()


def test_an_order_erpnext_refuses_is_rolled_back_and_the_others_go_on(site, erpnext):
	frappe, _state = site
	selling, _reservation = erpnext

	def make(name, kwargs):
		if name == "SO-2":
			raise Refused("SO-2 is out of date")
		return delivery_note(name)

	selling.make_delivery_note.side_effect = make
	result = module.make_pick_sheets(["SO-1", "SO-2"])
	assert result["delivery_notes"] == ["DN-SO-1"]
	assert result["failed"] == [{"order": "SO-2", "error": "SO-2 is out of date"}]
	frappe.db.rollback.assert_called_once_with(save_point=module.SAVEPOINT)


def back_ordered_order(name, warehouse_is_group=False):
	order = mock.Mock(
		items=[
			Row(
				name=f"{name}-line-1",
				item_code="BOLT",
				warehouse="Bin A",
				stock_qty=4,
				delivered_qty=0,
				conversion_factor=1,
				reserve_stock=1,
			),
		]
	)
	order.name = name
	return order


@pytest.fixture
def back_orders(site, erpnext):
	"""SO-1 and SO-3 back ordered, each needing 4 BOLT in Bin A, with `free` BOLT free to reserve."""
	frappe, state = site
	_selling, reservation = erpnext
	state["stages"] = {"SO-1": "Back ordered", "SO-2": "Ready", "SO-3": "Back ordered"}
	orders = {name: back_ordered_order(name) for name in ("SO-1", "SO-3")}
	stock = {"free": 4}
	reservation.get_sre_reserved_qty_details_for_voucher.return_value = {}
	reservation.get_available_qty_to_reserve.side_effect = lambda item, warehouse: stock["free"]
	frappe.get_doc.side_effect = lambda doctype, name: orders[name]
	frappe.get_cached_value.return_value = 0

	def reserve(order):
		def run(notify):
			stock["free"] -= 4
			state["stages"][order.name] = "Ready"

		return run

	for order in orders.values():
		order.create_stock_reservation_entries.side_effect = reserve(order)
	yield orders, stock


def test_fill_whole_orders_first_gives_the_stock_to_the_first_order_and_skips_the_next(back_orders):
	orders, _stock = back_orders
	with mock.patch.object(module, "fill_whole_orders_first", return_value=True):
		result = module.reserve_stock(["SO-3", "SO-1", "SO-2"])
	# SO-1 has the older Delivery Date, so it is first in the queue.
	assert result["reserved"] == [{"order": "SO-1", "stage": "Ready"}]
	assert result["skipped"] == [
		{"order": "SO-2", "stage": "Ready", "reason": ""},
		{"order": "SO-3", "stage": "Back ordered", "reason": "not enough free stock"},
	]
	orders["SO-3"].create_stock_reservation_entries.assert_not_called()


def test_spread_in_queue_order_reserves_for_every_back_ordered_order(back_orders):
	orders, stock = back_orders
	stock["free"] = 0
	with mock.patch.object(module, "fill_whole_orders_first", return_value=False):
		result = module.reserve_stock(["SO-1", "SO-3"])
	assert [row["order"] for row in result["reserved"]] == ["SO-1", "SO-3"]


def test_a_line_in_a_group_warehouse_cannot_be_filled(site, erpnext):
	frappe, _state = site
	_selling, reservation = erpnext
	reservation.get_sre_reserved_qty_details_for_voucher.return_value = {}
	reservation.get_available_qty_to_reserve.return_value = 100
	frappe.get_cached_value.return_value = 1
	assert module.can_fill_order(back_ordered_order("SO-1")) is False

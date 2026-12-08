# License: MIT

import sys
from unittest import mock

import pytest

from hub_erp.shipping import manual_note as module


class Refused(Exception):
	"""Stands in for the error `frappe.throw` raises."""


class Row(dict):
	__getattr__ = dict.get


class Order(dict):
	"""A Sales Order as the `onload` hook gets it."""

	def set_onload(self, key, value):
		self.setdefault("__onload", {})[key] = value


@pytest.fixture
def erpnext_mapper():
	mapper = mock.MagicMock(return_value="the ERP's draft note")
	sales_order = mock.MagicMock(make_delivery_note=mapper)
	with mock.patch.dict(sys.modules, {"erpnext.selling.doctype.sales_order.sales_order": sales_order}):
		yield mapper


def site(stage="", reservation=1, drafts=()):
	"""The site of one order, `SO-1`, in `stage`, with Stock Settings' Stock Reservation and the order's draft notes."""
	frappe = mock.MagicMock()
	frappe.throw.side_effect = Refused
	frappe.db.get_value.return_value = stage
	frappe.db.get_single_value.return_value = reservation
	patches = (
		mock.patch.object(module, "frappe", frappe),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "draft_rows", return_value=[Row(parent=name) for name in drafts]),
	)
	for patch in patches:
		patch.start()
	return frappe


@pytest.fixture(autouse=True)
def stop_patches():
	yield
	mock.patch.stopall()


def test_a_ready_order_is_told_to_print_its_pick_sheet(erpnext_mapper):
	frappe = site(stage="Ready")
	with pytest.raises(Refused):
		module.make_delivery_note("SO-1")
	erpnext_mapper.assert_not_called()
	assert frappe.throw.call_args.args[0] == (
		"SO-1 is in Ready, so it ships through its pick sheet: tick it in Ready and use Actions > Print pick sheets."
	)


def test_a_picking_order_is_told_its_open_pick_sheet(erpnext_mapper):
	frappe = site(stage="Picking", drafts=["SO-1-1", "SO-1-1", "MAT-DN-7"])
	with pytest.raises(Refused):
		module.make_delivery_note("SO-1")
	erpnext_mapper.assert_not_called()
	assert frappe.throw.call_args.args[0] == (
		"SO-1 is in Picking, so it ships through its pick sheet. Open for it now: MAT-DN-7, SO-1-1."
	)


@pytest.mark.parametrize(
	("case", "stage", "reservation"),
	[
		("an order not in the queue (a service only)", "", 1),
		("a back ordered order", "Back ordered", 1),
		("an order on hold", "On hold", 1),
		("an order awaiting payment", "Awaiting payment", 1),
		("an order with a partner", "With partner", 1),
		("an order ready for pickup", "Ready for pickup", 1),
		("a shipped order", "Shipped", 1),
		("a collected order", "Collected", 1),
		("a site that does not reserve stock", "Ready", 0),
		("a site that does not reserve stock, picking", "Picking", 0),
	],
)
def test_the_erp_makes_the_note_as_before_for(erpnext_mapper, case, stage, reservation):
	site(stage=stage, reservation=reservation)
	assert module.make_delivery_note("SO-1", "target", {"for_reserved_stock": 1}) == "the ERP's draft note"
	erpnext_mapper.assert_called_once_with("SO-1", "target", {"for_reserved_stock": 1})


def test_a_person_who_may_not_read_the_order_learns_nothing_of_it(erpnext_mapper):
	frappe = site(stage="Ready")
	frappe.has_permission.side_effect = PermissionError
	with pytest.raises(PermissionError):
		module.make_delivery_note("SO-1")
	frappe.db.get_value.assert_not_called()


@pytest.mark.parametrize(
	("stage", "reservation", "flag"),
	[
		("Ready", 1, True),
		("Picking", 1, True),
		("Back ordered", 1, False),
		("Shipped", 1, False),
		("Ready", 0, False),
	],
)
def test_the_form_is_told_whether_the_order_ships_through_its_pick_sheet(stage, reservation, flag):
	site(reservation=reservation)
	order = Order(ship_stage=stage)
	module.show_flow(order)
	assert order["__onload"] == {"ships_by_pick_sheet": flag}

# License: MIT

import sys
from unittest import mock

import pytest

from hub_erp.shipping import short as module


class Refused(Exception):
	"""Stands in for the error `frappe.throw` raises, and for a permission check that fails."""


class Row(dict):
	__getattr__ = dict.get


class StockEntry:
	"""A new Stock Entry: a draft after `insert`, submitted after `submit`."""

	def __init__(self):
		self.items = []
		self.docstatus = 0
		self.name = None
		self.submit = mock.Mock(side_effect=lambda: setattr(self, "docstatus", 1))

	def append(self, table, row):
		assert table == "items"
		self.items.append(Row(row))

	def insert(self):
		self.name = "STE-0001"


def line(item_code="BOLT", stock_qty=2, scanned_qty=1, conversion_factor=1, **more):
	return Row(
		name=f"DNI-{item_code}",
		item_code=item_code,
		stock_qty=stock_qty,
		scanned_qty=scanned_qty,
		conversion_factor=conversion_factor,
		qty=stock_qty / conversion_factor,
		stock_uom="Nos",
		warehouse="Shelf B - CO",
		so_detail=f"SOI-{item_code}",
		against_sales_order="SO-1",
		**more,
	)


@pytest.fixture
def site():
	state = {"part_shipments": False, "stage": "Back ordered", "entry": StockEntry()}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "SERVICE"),
		mock.patch.object(module, "part_shipments_allowed", side_effect=lambda: state["part_shipments"]),
		mock.patch.object(
			module, "refresh_order", side_effect=lambda name, part_shipments=None: state["stage"]
		),
	):
		frappe.throw.side_effect = Refused
		frappe.new_doc.side_effect = lambda doctype: state["entry"]
		frappe.get_cached_value.side_effect = lambda doctype, name, field: f"{field} of {name}"
		yield frappe, state


@pytest.fixture
def erpnext():
	"""The ERP's own unreserve, as the action imports it."""
	reservation = mock.MagicMock()
	with mock.patch.dict(
		sys.modules, {"erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry": reservation}
	):
		yield reservation


def pick_sheet(frappe, *rows):
	note = mock.Mock(name="note", docstatus=0, ship_queue_scan=1, company="Co", items=list(rows))
	note.name = "DN-0001"
	note.get.side_effect = lambda field: getattr(note, field)
	note.remove.side_effect = note.items.remove
	order = mock.Mock(name="order")
	frappe.get_doc.side_effect = lambda doctype, name=None: note if doctype == "Delivery Note" else order
	return note


def reserved_again(frappe, qty):
	"""The order's line is reserved again for `qty` stock units, with the ERP's own reserve."""
	frappe.get_doc("Sales Order", "SO-1").create_stock_reservation_entries.assert_called_once_with(
		items_details=[
			{
				"sales_order_item": "SOI-BOLT",
				"item_code": "BOLT",
				"warehouse": "Shelf B - CO",
				"qty_to_reserve": qty,
				"conversion_factor": 1,
			}
		],
		notify=False,
	)


def test_a_short_line_loses_its_reservation_on_the_order(site, erpnext):
	frappe, _state = site
	pick_sheet(frappe, line("BOLT", stock_qty=2, scanned_qty=1))
	module.mark_short("DN-0001", "DNI-BOLT")
	erpnext.cancel_stock_reservation_entries.assert_called_once_with(
		"Sales Order", "SO-1", voucher_detail_no="SOI-BOLT", notify=False
	)


def test_the_missing_units_are_taken_out_of_stock_by_a_submitted_material_issue(site, erpnext):
	frappe, state = site
	pick_sheet(frappe, line("BOLT", stock_qty=3, scanned_qty=1))
	result = module.mark_short("DN-0001", "DNI-BOLT")
	entry = state["entry"]
	assert entry.stock_entry_type == "Material Issue"
	assert entry.company == "Co"
	assert entry.items == [
		{
			"item_code": "BOLT",
			"s_warehouse": "Shelf B - CO",
			"qty": 2,
			"uom": "Nos",
			"stock_uom": "Nos",
			"conversion_factor": 1,
			"expense_account": "stock_adjustment_account of Co",
			"cost_center": "cost_center of Co",
		}
	]
	assert entry.remarks == (
		"Short on Delivery Note DN-0001 for Sales Order SO-1: 1 of 3 BOLT scanned, 2 missing. "
		"Taken out of Shelf B - CO."
	)
	assert (entry.docstatus, result["stock_entry"]) == (1, "STE-0001")
	entry.submit.assert_called_once_with()


def test_with_whole_orders_only_the_note_is_deleted_and_the_order_goes_back_ordered(site, erpnext):
	frappe, state = site
	pick_sheet(frappe, line("BOLT", stock_qty=2, scanned_qty=1), line("NUT", stock_qty=1, scanned_qty=1))
	state["part_shipments"] = False
	state["stage"] = "Back ordered"
	result = module.mark_short("DN-0001", "DNI-BOLT")
	frappe.delete_doc.assert_called_once_with("Delivery Note", "DN-0001")
	frappe.get_doc("Sales Order", "SO-1").create_stock_reservation_entries.assert_not_called()
	assert result["outcome"] == "deleted"
	assert result["stage"] == "Back ordered"


def test_with_part_shipments_the_note_line_is_reduced_to_what_is_scanned(site, erpnext):
	frappe, state = site
	state["part_shipments"] = True
	# 2 cartons of 12 on the line, one carton scanned: the line goes down to 1 carton.
	bolt = line("BOLT", stock_qty=24, scanned_qty=12, conversion_factor=12)
	note = pick_sheet(frappe, bolt, line("NUT", stock_qty=1, scanned_qty=1))
	order = frappe.get_doc("Sales Order", "SO-1")
	# The ERP refuses a reserve on stock the Material Issue has not taken out yet.
	order.create_stock_reservation_entries.side_effect = lambda **kwargs: (
		None if state["entry"].docstatus == 1 else pytest.fail("reserved before the Material Issue")
	)
	result = module.mark_short("DN-0001", "DNI-BOLT")
	assert bolt.qty == 1
	note.save.assert_called_once_with()
	frappe.delete_doc.assert_not_called()
	assert result["outcome"] == "reduced"
	# The 12 scanned units stay held, so no other order can take them before the note ships.
	reserved_again(frappe, 12)


def test_with_part_shipments_a_short_that_leaves_part_of_a_pack_is_refused(site, erpnext):
	frappe, state = site
	state["part_shipments"] = True
	# 2 Box of 12, 12 scanned, 5 short: 19 left is not a whole number of boxes.
	bolt = line("BOLT", stock_qty=24, scanned_qty=12, conversion_factor=12, uom="Box")
	note = pick_sheet(frappe, bolt, line("NUT", stock_qty=1, scanned_qty=1))
	with pytest.raises(Refused):
		module.mark_short("DN-0001", "DNI-BOLT", qty=5)
	assert frappe.throw.call_args.args[0] == (
		"Short leaves part of a Box. Short a whole Box, or change the line to Nos first."
	)
	erpnext.cancel_stock_reservation_entries.assert_not_called()
	frappe.new_doc.assert_not_called()
	assert bolt.qty == 2
	note.save.assert_not_called()
	frappe.delete_doc.assert_not_called()


def test_with_part_shipments_a_line_in_its_stock_uom_may_keep_part_of_a_unit(site, erpnext):
	frappe, state = site
	state["part_shipments"] = True
	# 2.5 of a stock-UOM line (factor 1), 1 short: 1.5 stays on the note.
	bolt = line("BOLT", stock_qty=2.5, scanned_qty=0, uom="Nos")
	note = pick_sheet(frappe, bolt, line("NUT", stock_qty=1, scanned_qty=1))
	result = module.mark_short("DN-0001", "DNI-BOLT", qty=1)
	assert bolt.qty == 1.5
	note.save.assert_called_once_with()
	assert result["outcome"] == "reduced"
	reserved_again(frappe, 1.5)


def test_with_part_shipments_a_line_with_nothing_scanned_leaves_the_note(site, erpnext):
	frappe, state = site
	state["part_shipments"] = True
	bolt, nut = line("BOLT", stock_qty=2, scanned_qty=0), line("NUT", stock_qty=1, scanned_qty=1)
	note = pick_sheet(frappe, bolt, nut)
	module.mark_short("DN-0001", "DNI-BOLT")
	assert note.items == [nut]
	note.save.assert_called_once_with()
	frappe.get_doc("Sales Order", "SO-1").create_stock_reservation_entries.assert_not_called()


def test_with_part_shipments_a_note_left_with_no_stock_line_is_deleted(site, erpnext):
	frappe, state = site
	state["part_shipments"] = True
	pick_sheet(frappe, line("BOLT", stock_qty=2, scanned_qty=0), line("SERVICE", stock_qty=1, scanned_qty=0))
	result = module.mark_short("DN-0001", "DNI-BOLT")
	frappe.delete_doc.assert_called_once_with("Delivery Note", "DN-0001")
	assert result["outcome"] == "deleted"


def test_a_short_quantity_below_what_is_missing_keeps_the_rest_to_scan(site, erpnext):
	frappe, state = site
	state["part_shipments"] = True
	bolt = line("BOLT", stock_qty=5, scanned_qty=1)
	pick_sheet(frappe, bolt)
	module.mark_short("DN-0001", "DNI-BOLT", qty=2)
	assert bolt.qty == 3
	assert state["entry"].items[0]["qty"] == 2
	reserved_again(frappe, 3)


def test_a_user_erpnext_refuses_to_submit_the_stock_entry_for_changes_nothing(site, erpnext):
	frappe, state = site
	order = mock.Mock()
	note = pick_sheet(frappe, line("BOLT", stock_qty=2, scanned_qty=1))
	frappe.get_doc.side_effect = lambda doctype, name=None: note if doctype == "Delivery Note" else order
	state["entry"].submit.side_effect = Refused
	with pytest.raises(Refused):
		module.mark_short("DN-0001", "DNI-BOLT")
	note.save.assert_not_called()
	frappe.delete_doc.assert_not_called()
	order.add_comment.assert_not_called()


def test_a_line_with_everything_scanned_is_refused(site, erpnext):
	frappe, _state = site
	pick_sheet(frappe, line("BOLT", stock_qty=2, scanned_qty=2))
	with pytest.raises(Refused):
		module.mark_short("DN-0001", "DNI-BOLT")
	assert frappe.throw.call_args.args[0] == "Nothing is short on BOLT: all 2 are scanned."
	erpnext.cancel_stock_reservation_entries.assert_not_called()


@pytest.mark.parametrize("qty", [0, -1, 2])
def test_a_short_quantity_of_nothing_or_more_than_is_missing_is_refused(site, erpnext, qty):
	frappe, _state = site
	pick_sheet(frappe, line("BOLT", stock_qty=2, scanned_qty=1))
	with pytest.raises(Refused):
		module.mark_short("DN-0001", "DNI-BOLT", qty=qty)
	assert frappe.throw.call_args.args[0] == "Enter a quantity above 0 and up to 1 for BOLT."
	erpnext.cancel_stock_reservation_entries.assert_not_called()


def test_a_note_that_is_not_a_draft_pick_sheet_is_refused(site, erpnext):
	frappe, _state = site
	note = pick_sheet(frappe, line("BOLT", stock_qty=2, scanned_qty=1))
	for changed in ({"docstatus": 1}, {"ship_queue_scan": 0}):
		vars(note).update(changed)
		with pytest.raises(Refused):
			module.mark_short("DN-0001", "DNI-BOLT")
		assert frappe.throw.call_args.args[0] == "Only a draft pick sheet can have a part marked short."
	erpnext.cancel_stock_reservation_entries.assert_not_called()


def test_a_line_that_is_not_a_stock_line_of_the_note_is_refused(site, erpnext):
	frappe, _state = site
	pick_sheet(frappe, line("SERVICE", stock_qty=1, scanned_qty=0))
	for name in ("DNI-SERVICE", "DNI-NOTHING"):
		with pytest.raises(Refused):
			module.mark_short("DN-0001", name)
		assert frappe.throw.call_args.args[0] == "This line is not a stock line of the pick sheet."
	erpnext.cancel_stock_reservation_entries.assert_not_called()


def test_the_order_gets_a_comment_that_says_why_it_lost_the_part(site, erpnext):
	frappe, _state = site
	order = mock.Mock()
	note = pick_sheet(frappe, line("BOLT", stock_qty=3, scanned_qty=1))
	frappe.get_doc.side_effect = lambda doctype, name=None: note if doctype == "Delivery Note" else order
	module.mark_short("DN-0001", "DNI-BOLT")
	order.add_comment.assert_called_once_with(
		"Info",
		"BOLT is short by 2 on Delivery Note DN-0001. Stock Entry STE-0001 took the missing units out of stock.",
	)

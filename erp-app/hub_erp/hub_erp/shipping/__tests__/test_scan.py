# License: MIT

import sys
from unittest import mock

import pytest

from hub_erp.shipping import scan as module


class Refused(Exception):
	"""Stands in for the error `frappe.throw` raises."""


class Row(dict):
	__getattr__ = dict.get


class Note:
	def __init__(self, ship_queue_scan, items):
		self.ship_queue_scan, self.items = ship_queue_scan, items

	def get(self, fieldname):
		return getattr(self, fieldname)


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "SERVICE"),
	):
		frappe.throw.side_effect = Refused
		yield frappe


@pytest.fixture
def erpnext_scan():
	utils = mock.MagicMock()
	utils.scan_barcode.return_value = {}
	with mock.patch.dict(sys.modules, {"erpnext.stock.utils": utils}):
		yield utils.scan_barcode


def note(*rows, flagged=True):
	return Note(ship_queue_scan=1 if flagged else 0, items=list(rows))


def test_a_marked_note_with_every_stock_line_scanned_may_be_submitted(site):
	module.check_scanned(
		note(
			Row(item_code="BOLT", stock_qty=4, scanned_qty=4),
			Row(item_code="NUT", stock_qty=2, scanned_qty=2),
		)
	)
	site.throw.assert_not_called()


def test_a_service_line_needs_no_scan(site):
	module.check_scanned(
		note(Row(item_code="BOLT", stock_qty=1, scanned_qty=1), Row(item_code="SERVICE", stock_qty=1))
	)
	site.throw.assert_not_called()


def test_a_marked_note_is_refused_and_names_each_line_not_fully_scanned(site):
	with pytest.raises(Refused):
		module.check_scanned(
			note(
				Row(item_code="BOLT", stock_qty=4, scanned_qty=3),
				Row(item_code="NUT", stock_qty=2, scanned_qty=2),
				Row(item_code="AXLE", stock_qty=1),
			)
		)
	message = site.throw.call_args.args[0]
	assert (
		message
		== "Scan every part before you submit.<br>BOLT: 3.0 of 4.0 scanned<br>AXLE: 0.0 of 1.0 scanned"
	)


def test_a_note_made_any_other_way_is_not_checked(site):
	module.check_scanned(note(Row(item_code="BOLT", stock_qty=4, scanned_qty=0), flagged=False))
	site.throw.assert_not_called()


def test_the_item_code_in_the_message_is_escaped(site):
	with pytest.raises(Refused):
		module.check_scanned(note(Row(item_code="<b>X</b>", stock_qty=1, scanned_qty=0)))
	assert "<b>X</b>" not in site.throw.call_args.args[0]


def test_a_barcode_erpnext_knows_is_answered_as_erpnext_answers(site, erpnext_scan):
	erpnext_scan.return_value = {"item_code": "BOLT", "barcode": "BOLT"}
	assert module.scan_part("BOLT", {"company": "Co"}) == {
		"item_code": "BOLT",
		"barcode": "BOLT",
		"stock_qty_per_scan": 1,
	}
	erpnext_scan.assert_called_once_with("BOLT", {"company": "Co"})


def test_a_typed_part_number_with_no_barcode_counts_as_a_scan(site, erpnext_scan):
	site.db.get_value.return_value = "BOLT"
	assert module.scan_part(" bolt ") == {"item_code": "BOLT", "stock_qty_per_scan": 1}
	site.db.get_value.assert_called_once_with("Item", "bolt", "name")


def test_text_that_is_no_part_finds_nothing(site, erpnext_scan):
	site.db.get_value.return_value = None
	assert module.scan_part("nothing") == {}


def test_a_carton_barcode_counts_what_is_in_the_carton(site, erpnext_scan):
	erpnext_scan.return_value = {"item_code": "BOLT", "barcode": "BOLT-C", "uom": "Carton"}
	site.db.get_value.return_value = 12
	assert module.scan_part("BOLT-C")["stock_qty_per_scan"] == 12
	site.db.get_value.assert_called_once_with(
		"UOM Conversion Detail", {"parent": "BOLT", "uom": "Carton"}, "conversion_factor"
	)


def test_a_carton_with_no_conversion_counts_one(site, erpnext_scan):
	erpnext_scan.return_value = {"item_code": "BOLT", "barcode": "BOLT-C", "uom": "Carton"}
	site.db.get_value.return_value = None
	assert module.scan_part("BOLT-C")["stock_qty_per_scan"] == 1


def test_the_check_compares_stock_units_so_a_pack_scan_counts(site):
	# 2 cartons of 12 on the line, one carton scanned: half the line.
	with pytest.raises(Refused):
		module.check_scanned(note(Row(item_code="BOLT", stock_qty=24, scanned_qty=12)))
	site.throw.reset_mock()
	module.check_scanned(note(Row(item_code="BOLT", stock_qty=24, scanned_qty=24)))
	site.throw.assert_not_called()


class Database:
	"""A few rows per DocType, found the way `frappe.db.get_value(doctype, filters, "name")` finds one."""

	def __init__(self, **tables):
		self.tables = tables

	def get_value(self, doctype, filters, fieldname):
		if isinstance(filters, str):
			filters = {"name": filters}
		for row in self.tables.get(doctype, []):
			if all(row.get(key) == value for key, value in filters.items()):
				return row["name"]


def database(site, readable=True, **tables):
	site.db = Database(**tables)
	site.has_permission.side_effect = lambda doctype, ptype, doc=None, **kwargs: readable


NOT_FOUND = "No open pick sheet has this number."


def test_the_name_of_a_draft_pick_sheet_opens_it(site):
	database(site, **{"Delivery Note": [{"name": "MAT-DN-1", "docstatus": 0, "ship_queue_scan": 1}]})
	assert module.open_by_scan("MAT-DN-1") == ["Form", "Delivery Note", "MAT-DN-1"]


def test_the_name_of_a_draft_pick_list_in_scan_mode_opens_it(site):
	database(
		site,
		**{"Pick List": [{"name": "STO-PICK-1", "docstatus": 0, "purpose": "Delivery", "scan_mode": 1}]},
	)
	assert module.open_by_scan("STO-PICK-1") == ["Form", "Pick List", "STO-PICK-1"]


def test_the_scanner_s_line_end_around_the_number_does_not_matter(site):
	database(site, **{"Delivery Note": [{"name": "MAT-DN-1", "docstatus": 0, "ship_queue_scan": 1}]})
	assert module.open_by_scan(" MAT-DN-1\n") == ["Form", "Delivery Note", "MAT-DN-1"]


@pytest.mark.parametrize(
	("case", "tables"),
	[
		(
			"a submitted pick sheet",
			{"Delivery Note": [{"name": "MAT-DN-1", "docstatus": 1, "ship_queue_scan": 1}]},
		),
		(
			"a note not made by Print pick sheets",
			{"Delivery Note": [{"name": "MAT-DN-1", "docstatus": 0, "ship_queue_scan": 0}]},
		),
		(
			"a Pick List with Scan Mode off",
			{"Pick List": [{"name": "MAT-DN-1", "docstatus": 0, "purpose": "Delivery", "scan_mode": 0}]},
		),
		(
			"a Pick List for a transfer",
			{
				"Pick List": [
					{"name": "MAT-DN-1", "docstatus": 0, "purpose": "Material Transfer", "scan_mode": 1}
				]
			},
		),
		("a number nobody has", {}),
	],
)
def test_anything_else_is_refused(site, case, tables):
	database(site, **tables)
	with pytest.raises(Refused):
		module.open_by_scan("MAT-DN-1")
	assert site.throw.call_args.args[0] == NOT_FOUND, case


def test_a_sheet_the_user_may_not_read_is_refused_like_one_that_is_not_there(site):
	database(
		site,
		readable=False,
		**{"Delivery Note": [{"name": "MAT-DN-1", "docstatus": 0, "ship_queue_scan": 1}]},
	)
	with pytest.raises(Refused):
		module.open_by_scan("MAT-DN-1")
	assert site.throw.call_args.args[0] == NOT_FOUND


def test_a_name_the_database_matches_loosely_is_not_the_exact_name(site):
	database(site, **{"Delivery Note": [{"name": "mat-dn-1", "docstatus": 0, "ship_queue_scan": 1}]})
	site.db.get_value = lambda doctype, filters, fieldname: "mat-dn-1"
	with pytest.raises(Refused):
		module.open_by_scan("MAT-DN-1")


def test_a_scan_that_is_no_part_but_is_a_sheet_number_answers_with_the_sheet(site, erpnext_scan):
	database(site, **{"Delivery Note": [{"name": "MAT-DN-2", "docstatus": 0, "ship_queue_scan": 1}]})
	assert module.scan_part("MAT-DN-2") == {"open_sheet": ["Form", "Delivery Note", "MAT-DN-2"]}


def test_a_part_comes_before_a_sheet_of_the_same_name(site, erpnext_scan):
	erpnext_scan.return_value = {"item_code": "MAT-DN-2", "barcode": "MAT-DN-2"}
	database(site, **{"Delivery Note": [{"name": "MAT-DN-2", "docstatus": 0, "ship_queue_scan": 1}]})
	assert "open_sheet" not in module.scan_part("MAT-DN-2")

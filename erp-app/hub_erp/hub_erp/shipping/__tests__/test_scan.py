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


def sheet(
	site,
	*rows,
	doctype="Delivery Note",
	name="MAT-DN-1",
	is_open=True,
	may_write=True,
	others=(),
	hand_over=False,
):
	"""A pick sheet `name` with `rows` for the fake site: a draft in the pack flow when `is_open`, and `others` are
	the names of more open pick sheets. The user may write it when `may_write`. It waits for hand-over when
	`hand_over`."""
	line_doctype = f"{doctype} Item"

	def get_value(dt, filters, fieldname=None, as_dict=False, **kwargs):
		if dt == doctype:
			if "ship_queue_hand_over" in filters:
				return name if hand_over else None

			return filters["name"] if is_open and filters["name"] in (name, *others) else None
		if dt == line_doctype:
			is_here = filters["parent"] == name and filters["parenttype"] == doctype
			return next((row for row in rows if is_here and row.name == filters["name"]), None)

	def has_permission(dt, ptype, doc=None, throw=False, **kwargs):
		if ptype == "write" and not may_write:
			raise Refused("no right")
		return True

	site.db.get_value.side_effect = get_value
	site.has_permission.side_effect = has_permission
	site.get_all.return_value = list(rows)


def line(name, item_code, stock_qty, scanned_qty=0):
	return Row(name=name, item_code=item_code, stock_qty=stock_qty, scanned_qty=scanned_qty)


def test_a_scan_adds_its_count_to_the_stored_count_of_the_line(site):
	sheet(site, line("R1", "BOLT", 4, 1), line("R2", "NUT", 2))
	module.save_scan("Delivery Note", "MAT-DN-1", "R1", 2)
	site.db.set_value.assert_called_once_with(
		"Delivery Note Item", "R1", "scanned_qty", 3, update_modified=False
	)


def test_the_save_answers_with_the_new_count_and_the_lines_still_short(site):
	sheet(site, line("R1", "BOLT", 4, 1), line("R2", "NUT", 2))
	assert module.save_scan("Delivery Note", "MAT-DN-1", "R1", 1) == {"count": 2, "short": ["R1", "R2"]}


def test_a_line_scanned_in_full_is_no_longer_short(site):
	sheet(site, line("R1", "BOLT", 4, 3), line("R2", "NUT", 2, 2), line("R3", "SERVICE", 1))
	assert module.save_scan("Delivery Note", "MAT-DN-1", "R1", 1)["short"] == []


def test_the_last_scan_into_a_note_that_waits_for_hand_over_works_its_order_out_again(site):
	# The save is a light write, so no `on_change` runs: without this the order would stay in Picking.
	sheet(site, line("R1", "BOLT", 4, 3), hand_over=True)
	site.get_all.side_effect = lambda doctype, **kwargs: (
		["SO-1", "SO-1"] if kwargs.get("pluck") else [line("R1", "BOLT", 4, 3)]
	)
	with mock.patch.object(module, "refresh_orders") as refresh_orders:
		module.save_scan("Delivery Note", "MAT-DN-1", "R1", 1)
	refresh_orders.assert_called_once_with(["SO-1", "SO-1"])


def test_a_scan_that_leaves_a_part_short_works_nothing_out_again(site):
	sheet(site, line("R1", "BOLT", 4, 1), hand_over=True)
	with mock.patch.object(module, "refresh_orders") as refresh_orders:
		module.save_scan("Delivery Note", "MAT-DN-1", "R1", 1)
	refresh_orders.assert_not_called()


def test_the_last_scan_into_an_ordinary_pick_sheet_works_nothing_out_again(site):
	sheet(site, line("R1", "BOLT", 4, 3))
	with mock.patch.object(module, "refresh_orders") as refresh_orders:
		module.save_scan("Delivery Note", "MAT-DN-1", "R1", 1)
	refresh_orders.assert_not_called()


def test_a_scan_past_the_line_is_refused_and_writes_nothing(site):
	sheet(site, line("R1", "BOLT", 4, 3))
	with pytest.raises(Refused):
		module.save_scan("Delivery Note", "MAT-DN-1", "R1", 2)
	assert site.throw.call_args.args[0] == "2 is more than the 1 left to scan on this line."
	site.db.set_value.assert_not_called()


def test_a_count_of_zero_is_refused(site):
	sheet(site, line("R1", "BOLT", 4, 1))
	with pytest.raises(Refused):
		module.save_scan("Delivery Note", "MAT-DN-1", "R1", 0)
	site.db.set_value.assert_not_called()


def test_a_line_that_is_not_on_the_sheet_is_refused(site):
	sheet(site, line("R1", "BOLT", 4))
	with pytest.raises(Refused):
		module.save_scan("Delivery Note", "MAT-DN-1", "OTHER-SHEETS-ROW", 1)
	assert site.throw.call_args.args[0] == "This line is not on this Delivery Note."
	site.db.set_value.assert_not_called()


def test_a_sheet_that_is_not_open_is_not_written(site):
	sheet(site, line("R1", "BOLT", 4), is_open=False)
	with pytest.raises(Refused):
		module.save_scan("Delivery Note", "MAT-DN-1", "R1", 1)
	assert site.throw.call_args.args[0] == "This Delivery Note is not open for scanning."
	site.db.set_value.assert_not_called()


def test_a_user_who_may_not_write_the_sheet_writes_nothing(site):
	sheet(site, line("R1", "BOLT", 4), may_write=False)
	with pytest.raises(Refused):
		module.save_scan("Delivery Note", "MAT-DN-1", "R1", 1)
	site.has_permission.assert_any_call("Delivery Note", "write", doc="MAT-DN-1", throw=True)
	site.db.set_value.assert_not_called()


def test_a_doctype_that_is_not_scanned_is_refused(site):
	sheet(site, line("R1", "BOLT", 4))
	with pytest.raises(Refused):
		module.save_scan("Sales Order", "MAT-DN-1", "R1", 1)
	site.db.set_value.assert_not_called()


def test_a_pick_list_counts_into_picked_qty(site):
	rows = [Row(name="L1", item_code="BOLT", stock_qty=4, picked_qty=1)]
	sheet(site, *rows, doctype="Pick List", name="STO-PICK-1")
	assert module.save_scan("Pick List", "STO-PICK-1", "L1", 3) == {"count": 4, "short": []}
	site.db.set_value.assert_called_once_with("Pick List Item", "L1", "picked_qty", 4, update_modified=False)


def test_the_tracking_number_is_written_on_the_note(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 1, 1))
	assert module.scan_tracking("MAT-DN-1", " 1Z999AA10123456784\n") == {
		"tracking": "1Z999AA10123456784",
		"short": [],
	}
	site.db.set_value.assert_called_once_with(
		"Delivery Note", "MAT-DN-1", "lr_no", "1Z999AA10123456784", update_modified=False
	)


def test_the_tracking_scan_names_the_lines_still_short(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 2, 1))
	assert module.scan_tracking("MAT-DN-1", "TRACK-1")["short"] == ["R1"]


def test_the_note_s_own_number_is_refused_as_a_tracking_number(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 1), others=("MAT-DN-2",))
	with pytest.raises(Refused):
		module.scan_tracking("MAT-DN-1", "MAT-DN-1")
	assert site.throw.call_args.args[0] == "MAT-DN-1 is a pick sheet number, not a tracking number."
	site.db.set_value.assert_not_called()


def test_another_open_sheet_s_number_in_the_tracking_box_opens_that_sheet(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 1), others=("MAT-DN-2",))
	assert module.scan_tracking("MAT-DN-1", "MAT-DN-2") == {
		"open_sheet": ["Form", "Delivery Note", "MAT-DN-2"]
	}
	site.db.set_value.assert_not_called()


def test_a_part_barcode_is_refused_as_a_tracking_number(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 1))
	erpnext_scan.return_value = {"item_code": "BOLT", "barcode": "BOLT"}
	with pytest.raises(Refused):
		module.scan_tracking("MAT-DN-1", "BOLT")
	assert site.throw.call_args.args[0] == "BOLT is a part, not a tracking number."
	site.db.set_value.assert_not_called()


def test_a_part_number_with_no_barcode_is_refused_as_a_tracking_number(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 1))
	get_value = site.db.get_value.side_effect
	site.db.get_value.side_effect = lambda dt, *args, **kwargs: (
		"NUT" if dt == "Item" else get_value(dt, *args, **kwargs)
	)
	with pytest.raises(Refused):
		module.scan_tracking("MAT-DN-1", "NUT")
	site.db.set_value.assert_not_called()


def test_a_tracking_number_longer_than_the_field_holds_is_refused(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 1))
	with pytest.raises(Refused):
		module.scan_tracking("MAT-DN-1", "9" * 141)
	site.db.set_value.assert_not_called()


def test_the_tracking_scan_needs_a_value(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 1))
	with pytest.raises(Refused):
		module.scan_tracking("MAT-DN-1", "  ")


def test_the_no_tracking_code_writes_no_number(site, erpnext_scan):
	sheet(site, line("R1", "BOLT", 2, 1))
	assert module.scan_tracking("MAT-DN-1", "NO-TRACKING") == {"no_tracking": 1, "short": ["R1"]}
	site.db.set_value.assert_not_called()


def test_still_short_names_the_stock_lines_left_and_skips_a_service_line_with_a_warehouse(site):
	freight = Row(name="R3", item_code="SERVICE", stock_qty=1, scanned_qty=0, warehouse="Stores")
	sheet(site, line("R1", "BOLT", 2, 2), line("R2", "NUT", 2, 1), freight)
	assert module.still_short("MAT-DN-1") == {"short": ["R2"]}


def test_still_short_is_empty_when_only_a_service_line_is_unscanned(site):
	freight = Row(name="R3", item_code="SERVICE", stock_qty=1, scanned_qty=0, warehouse="Stores")
	sheet(site, line("R1", "BOLT", 2, 2), freight)
	assert module.still_short("MAT-DN-1") == {"short": []}


@pytest.mark.parametrize("kwargs", [{"may_write": False}, {"is_open": False}])
def test_still_short_is_refused_unless_the_user_may_write_the_open_sheet(site, kwargs):
	sheet(site, line("R1", "BOLT", 2, 2), **kwargs)
	with pytest.raises(Refused):
		module.still_short("MAT-DN-1")


def test_the_finish_without_tracking_button_answers_like_the_code(site):
	sheet(site, line("R1", "BOLT", 2, 2))
	assert module.skip_tracking("MAT-DN-1") == {"no_tracking": 1, "short": []}
	site.db.set_value.assert_not_called()


@pytest.mark.parametrize(
	"call", [lambda: module.scan_tracking("MAT-DN-1", "T-1"), lambda: module.skip_tracking("MAT-DN-1")]
)
def test_a_user_who_may_not_write_the_note_cannot_give_it_tracking(site, erpnext_scan, call):
	sheet(site, line("R1", "BOLT", 1), may_write=False)
	with pytest.raises(Refused):
		call()
	site.db.set_value.assert_not_called()


def test_the_no_tracking_code_in_the_scan_part_box_is_not_a_part(site, erpnext_scan):
	assert module.scan_part("NO-TRACKING") == {"no_tracking": 1}
	erpnext_scan.assert_not_called()


def pick_list(site, *rows, **kwargs):
	"""An open Pick List `STO-PICK-1` with `rows` (lines that count into `picked_qty`)."""
	sheet(site, *rows, doctype="Pick List", name="STO-PICK-1", **kwargs)


def pick_line(name, item_code, stock_qty, picked_qty=0):
	return Row(name=name, item_code=item_code, stock_qty=stock_qty, picked_qty=picked_qty)


def test_the_tracking_number_of_a_pick_list_is_kept_on_the_list_until_its_note_is_made(site, erpnext_scan):
	pick_list(site, pick_line("L1", "BOLT", 1, 1))
	assert module.scan_tracking("STO-PICK-1", " 1Z999AA10123456784\n", "Pick List") == {
		"tracking": "1Z999AA10123456784",
		"short": [],
	}
	site.db.set_value.assert_called_once_with(
		"Pick List", "STO-PICK-1", "ship_queue_tracking_no", "1Z999AA10123456784", update_modified=False
	)


def test_a_pick_list_tracking_scan_names_the_lines_still_short(site, erpnext_scan):
	pick_list(site, pick_line("L1", "BOLT", 2, 1))
	assert module.scan_tracking("STO-PICK-1", "TRACK-1", "Pick List")["short"] == ["L1"]


def test_the_no_tracking_code_and_button_answer_for_a_pick_list_too(site, erpnext_scan):
	pick_list(site, pick_line("L1", "BOLT", 2, 1))
	assert module.scan_tracking("STO-PICK-1", "NO-TRACKING", "Pick List") == {
		"no_tracking": 1,
		"short": ["L1"],
	}
	assert module.skip_tracking("STO-PICK-1", "Pick List") == {"no_tracking": 1, "short": ["L1"]}
	site.db.set_value.assert_not_called()


def test_still_short_names_the_lines_of_a_pick_list_left_to_pick(site):
	pick_list(site, pick_line("L1", "BOLT", 2, 2), pick_line("L2", "NUT", 2, 1))
	assert module.still_short("STO-PICK-1", "Pick List") == {"short": ["L2"]}

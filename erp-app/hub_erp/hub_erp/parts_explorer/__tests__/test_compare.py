# License: MIT

from datetime import datetime
from unittest import mock

from hub_erp.parts_explorer import compare as module
from hub_erp.parts_explorer.types.comparison import Comparison


def bom_line(name, item_code, qty, **values):
	return {"name": name, "item_code": item_code, "qty": qty, "amount": qty * 2, **values}


# BOM-F63-001 (older) and BOM-F63-002 (newer), worked out by hand:
#   BOLT    4 -> 6, Dyaco No. "7" -> "7, 53-31", Amount 8 -> 12   changed
#   NUT     2 -> 2                                                 same
#   WASHER  1 -> (gone)                                            removed
#   MOTOR   (new) 1                                                added
OLDER = [
	bom_line("o1", "BOLT", 4, dyaco_no="7", bom_no=None),
	bom_line("o2", "NUT", 2),
	bom_line("o3", "WASHER", 1),
]
NEWER = [
	bom_line("n1", "BOLT", 6, dyaco_no="7, 53-31", bom_no=None),
	bom_line("n2", "NUT", 2),
	bom_line("n4", "MOTOR", 1),
]
# What ERPNext's get_bom_diff(older, newer) says. The values are the text it formats for the screen.
DIFF = {
	"added": [["items", {"name": "n4", "item_code": "MOTOR"}], ["operations", {"name": "x1"}]],
	"removed": [["items", {"name": "o3", "item_code": "WASHER"}]],
	"row_changed": [
		(
			"items",
			0,
			"BOLT",
			[["qty", "4.000", "6.000"], ["dyaco_no", "7", "7, 53-31"], ["amount", "8", "12"]],
		),
		("operations", 0, "Cut", [["time_in_mins", "5", "6"]]),
	],
	"changed": [["name", "BOM-F63-001", "BOM-F63-002"], ["quantity", "1.000", "2.000"]],
}


def test_the_lines_only_the_newer_bom_has_are_added_and_only_the_older_has_are_removed():
	found = module.compare(DIFF, OLDER, NEWER)
	assert found.added == frozenset({"n4"})
	assert found.removed == frozenset({"o3"})


def test_a_changed_line_keeps_the_older_value_of_each_field_that_changed_not_the_screen_text():
	found = module.compare(DIFF, OLDER, NEWER)
	# The line is the newer BOM's (n1). The old Qty is the number 4, not the diff's "4.000".
	assert found.changed == {"n1": {"qty": 4, "dyaco_no": "7", "amount": 8}}


def test_a_changed_sub_bom_is_named_by_the_column_that_shows_it():
	older = [bom_line("o1", "MOTOR", 1, bom_no="BOM-MOTOR-001")]
	newer = [bom_line("n1", "MOTOR", 1, bom_no="BOM-MOTOR-002")]
	diff = {
		"added": [],
		"removed": [],
		"row_changed": [("items", 0, "MOTOR", [["bom_no", "BOM-MOTOR-001", "BOM-MOTOR-002"]])],
		"changed": [],
	}
	assert module.compare(diff, older, newer).changed == {"n1": {"bom": "BOM-MOTOR-001"}}


def test_a_part_listed_twice_marks_the_line_at_the_place_the_diff_gives():
	# ERPNext diffs each newer line with the last older line of its part: line A (1) with o1 (2) changed,
	# line B (2) with o1 (2) is the same. The diff gives line A's place, 0.
	older = [bom_line("o1", "BOLT", 2)]
	newer = [bom_line("nA", "BOLT", 1), bom_line("nB", "BOLT", 2)]
	diff = {
		"added": [],
		"removed": [],
		"row_changed": [("items", 0, "BOLT", [["qty", "2.000", "1.000"], ["amount", "4", "2"]])],
		"changed": [],
	}
	assert module.compare(diff, older, newer).changed == {"nA": {"qty": 2, "amount": 4}}


def test_only_the_lines_of_the_bom_count_not_its_operations():
	found = module.compare(DIFF, OLDER, NEWER)
	assert "x1" not in found.added
	assert list(found.changed) == ["n1"]


def test_the_fields_of_the_bom_itself_that_differ_leave_out_its_name():
	assert module.compare(DIFF, OLDER, NEWER).header == [("quantity", "1.000", "2.000")]


def test_two_bom_that_are_the_same_have_nothing_to_show():
	same = {"added": [], "removed": [], "row_changed": [], "changed": []}
	assert module.compare(same, OLDER, OLDER) == Comparison()


def made(*moments):
	return [
		{"name": name, "creation": datetime(2026, month, day, hour)} for name, month, day, hour in moments
	]


def test_the_previous_version_is_the_newest_bom_made_before_this_one():
	earlier = made(("BOM-F63-002", 3, 2, 9), ("BOM-F63-001", 1, 10, 9))
	assert module.pick_previous(earlier, "BOM-F63-003", datetime(2026, 10, 15, 9)) == "BOM-F63-002"


def test_the_first_bom_of_an_item_has_no_previous_version():
	assert module.pick_previous([], "BOM-F63-001", datetime(2026, 1, 10, 9)) == ""


def test_two_boms_made_at_the_same_moment_go_by_name_and_a_bom_is_not_its_own_previous():
	same = datetime(2026, 3, 2, 9)
	earlier = made(("BOM-F63-003", 3, 2, 9), ("BOM-F63-002", 3, 2, 9), ("BOM-F63-001", 1, 10, 9))
	assert module.pick_previous(earlier, "BOM-F63-002", same) == "BOM-F63-001"
	assert module.pick_previous(earlier, "BOM-F63-003", same) == "BOM-F63-002"


def test_the_previous_version_is_asked_of_the_same_items_submitted_boms_made_up_to_this_moment():
	created = datetime(2026, 10, 15, 9)
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_value.return_value = ("F63", created)
		frappe.get_list.return_value = made(("BOM-F63-001", 1, 10, 9))
		assert module.previous_version("BOM-F63-002") == "BOM-F63-001"
	filters = frappe.get_list.call_args.kwargs["filters"]
	assert filters == {
		"item": "F63",
		"docstatus": 1,
		"name": ["!=", "BOM-F63-002"],
		"creation": ["<=", created],
	}

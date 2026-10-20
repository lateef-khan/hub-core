# License: MIT

from datetime import date
from unittest import mock

import pytest

from hub_erp.ordering.types.stock_levels import StockLevels
from hub_erp.parts_explorer import items
from hub_erp.parts_explorer import rows as module
from hub_erp.parts_explorer.types.filters import Filters
from hub_erp.parts_explorer.types.item_info import ItemInfo
from hub_erp.usage.types.stock_warehouse import StockWarehouse


def part(name, group="Fasteners", **values):
	return ItemInfo(
		**{
			"name": name,
			"item_name": f"{name} name",
			"item_group": group,
			"stock_uom": "Nos",
			"brand": "",
			"disabled": False,
			"end_of_life": None,
			"has_variants": False,
			"variant_of": "",
			"image": "",
			**values,
		}
	)


def line(name, item_code, qty, bom_no=None, **values):
	return {
		"name": name,
		"item_code": item_code,
		"qty": qty,
		"stock_qty": qty,
		"uom": "Nos",
		"bom_no": bom_no,
		**values,
	}


class Site:
	"""What the row builder reads from ERPNext, made up: the BOMs, Items, stock, alternatives and machines."""

	def __init__(self):
		self.boms = {}
		self.bom_quantity = {}
		self.items = {}
		self.levels = {}
		self.alternatives = {}
		self.machines = {}
		self.listed = []


@pytest.fixture
def site():
	site = Site()
	site.items = {
		"BOLT": part("BOLT"),
		"NUT": part("NUT"),
		"MOTOR": part("MOTOR", "Spare Parts"),
		"OLD": part("OLD", disabled=True),
	}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(items, "_", side_effect=lambda text: text),
		mock.patch.object(module, "getdate", return_value=date(2026, 10, 20)),
		mock.patch.object(module, "line_fields", return_value=[{"fieldname": "dyaco_no"}]),
		mock.patch.object(module, "resolve_warehouse") as resolve,
		mock.patch.object(module, "read_lines", side_effect=lambda bom: site.boms[bom]),
		mock.patch.object(module, "read_bom_quantity", side_effect=lambda bom: site.bom_quantity.get(bom, 1)),
		mock.patch.object(
			module,
			"read_items",
			side_effect=lambda codes: {c: site.items[c] for c in codes if c in site.items},
		),
		mock.patch.object(module, "find_items", side_effect=lambda *_args: site.listed),
		mock.patch.object(
			module,
			"read_stock_levels",
			side_effect=lambda codes, _w: {c: site.levels[c] for c in codes if c in site.levels},
		),
		mock.patch.object(
			module,
			"read_alternatives",
			side_effect=lambda codes, _s: {c: site.alternatives[c] for c in codes if c in site.alternatives},
		),
		mock.patch.object(
			module,
			"read_default_boms",
			side_effect=lambda codes: {c: site.machines[c] for c in codes if c in site.machines},
		),
		mock.patch.object(module, "count_attachments", side_effect=lambda items: {"BOLT": 1}),
	):
		resolve.return_value = StockWarehouse("Stores - TC", "Test Company", 2, 3)
		frappe.get_all.return_value = ["Machines", "Fasteners"]
		frappe.db.get_value.return_value = (1, 2)
		frappe.has_permission.return_value = True
		site.frappe = frappe
		yield site


def shown(rows):
	return [(row.item_code, row.indent, row.qty) for row in rows]


def build(site, **filters):
	return module.build(Filters(**filters), [])


def test_a_bom_lists_its_lines_with_their_quantity_uom_and_dyaco_no(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4, dyaco_no="7"), line("2", "NUT", 2, uom="Box")]
	rows = build(site, bom="BOM-M-001")
	assert shown(rows) == [("BOLT", 0, 4), ("NUT", 0, 2)]
	assert [row.uom for row in rows] == ["Nos", "Box"]
	assert rows[0].to_dict()["dyaco_no"] == "7"
	assert rows[0].key == "bom:BOM-M-001/line:1"


def test_stock_columns_come_from_the_bin_sums(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4), line("2", "NUT", 2)]
	site.levels = {
		"BOLT": StockLevels(actual=13, reserved=4, ordered=20),
		"NUT": StockLevels(actual=2, reserved=4, ordered=7),
	}
	bolt, nut = build(site, bom="BOM-M-001")
	assert (bolt.stock, bolt.reserved, bolt.back_order, bolt.available, bolt.on_order) == (13, 4, 0, 9, 20)
	assert (nut.stock, nut.reserved, nut.back_order, nut.available, nut.on_order) == (2, 4, 2, -2, 7)


def test_a_part_with_no_bin_has_zero_stock(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4)]
	row = build(site, bom="BOM-M-001")[0]
	assert (row.stock, row.reserved, row.back_order, row.available, row.on_order) == (0, 0, 0, 0, 0)


def test_a_sub_bom_opens_under_its_line_with_the_quantity_multiplied_down(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4), line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001")]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2), line("4", "BOLT", 3)]
	rows = build(site, bom="BOM-M-001")
	# 2 motors x 2 nuts, and 2 motors x 3 bolts.
	assert shown(rows) == [("BOLT", 0, 4), ("MOTOR", 0, 2), ("NUT", 1, 4), ("BOLT", 1, 6)]
	assert rows[2].key == "bom:BOM-M-001/line:2/bom:BOM-MOTOR-001/line:3"


def test_a_sub_bom_that_makes_more_than_one_scales_its_lines_by_the_share_needed(site):
	site.boms["BOM-M-001"] = [line("2", "MOTOR", 5, bom_no="BOM-MOTOR-001")]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 8)]
	site.bom_quantity["BOM-MOTOR-001"] = 2
	# 5 motors from a BOM of 2 motors that uses 8 nuts: 5 / 2 x 8 = 20.
	assert shown(build(site, bom="BOM-M-001")) == [("MOTOR", 0, 5), ("NUT", 1, 20)]


def test_a_sub_bom_under_a_line_in_another_uom_scales_by_the_lines_stock_quantity(site):
	site.boms["BOM-M-001"] = [line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001", uom="Box", stock_qty=20)]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 3)]
	# 2 Box of 10 motors each is 20 motors, and each motor uses 3 nuts: 60, as ERPNext's BOM Explorer shows.
	assert shown(build(site, bom="BOM-M-001")) == [("MOTOR", 0, 2), ("NUT", 1, 60)]


def test_a_bom_that_contains_itself_is_opened_once(site):
	site.boms["BOM-M-001"] = [line("1", "MOTOR", 1, bom_no="BOM-M-001")]
	assert shown(build(site, bom="BOM-M-001")) == [("MOTOR", 0, 1)]


def test_a_sub_bom_the_user_may_not_read_stays_closed(site):
	site.boms["BOM-M-001"] = [line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001")]
	site.frappe.has_permission.side_effect = lambda doctype, ptype, doc=None, **kw: doc != "BOM-MOTOR-001"
	assert shown(build(site, bom="BOM-M-001")) == [("MOTOR", 0, 2)]


def test_a_line_with_a_disabled_item_shows_only_when_asked(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "OLD", 1)]
	assert [row.item_code for row in build(site, bom="BOM-M-001")] == ["BOLT"]
	rows = build(site, bom="BOM-M-001", show_disabled=True)
	assert [(row.item_code, row.status) for row in rows] == [("BOLT", "Enabled"), ("OLD", "Disabled")]


def test_search_keeps_the_lines_with_the_text_in_the_code_the_name_or_a_list_view_field(site):
	site.boms["BOM-M-001"] = [
		line("1", "BOLT", 1, dyaco_no="53-31"),
		line("2", "NUT", 1, dyaco_no="7"),
		line("3", "MOTOR", 1),
	]
	assert [row.item_code for row in build(site, bom="BOM-M-001", search="nut")] == ["NUT"]
	assert [row.item_code for row in build(site, bom="BOM-M-001", search="NAME")] == ["BOLT", "NUT", "MOTOR"]
	assert [row.item_code for row in build(site, bom="BOM-M-001", search="53-31")] == ["BOLT"]


def test_a_line_that_does_not_match_stays_as_the_parent_of_one_that_does(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001")]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2)]
	assert shown(build(site, bom="BOM-M-001", search="nut")) == [("MOTOR", 0, 2), ("NUT", 1, 4)]


def test_item_group_includes_the_groups_under_it(site):
	site.frappe.get_all.return_value = ["Spare Parts", "Fasteners"]
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "MOTOR", 1)]
	assert [row.item_code for row in build(site, bom="BOM-M-001", item_group="Spare Parts")] == [
		"BOLT",
		"MOTOR",
	]
	site.frappe.get_all.return_value = ["Fasteners"]
	assert [row.item_code for row in build(site, bom="BOM-M-001", item_group="Fasteners")] == ["BOLT"]


def test_a_filter_of_another_app_keeps_the_lines_it_matches(site):
	class Only:
		fieldname = "dyaco_no"

		def matches(self, line, value):
			return line["dyaco_no"] == value

	site.boms["BOM-M-001"] = [line("1", "BOLT", 1, dyaco_no="7"), line("2", "NUT", 1, dyaco_no="8")]
	rows = module.build(Filters(bom="BOM-M-001", extra={"dyaco_no": "7"}), [Only()])
	assert [row.item_code for row in rows] == ["BOLT"]


def test_without_a_bom_the_items_that_match_are_listed_and_one_with_a_default_bom_is_a_machine(site):
	site.listed = [part("M1", "Machines"), part("BOLT")]
	site.items.update({item.name: item for item in site.listed})
	site.machines = {"M1": "BOM-M1-002"}
	rows = build(site, item_group="Machines")
	assert [(row.key, row.kind, row.bom) for row in rows] == [
		("item:M1", "machine", "BOM-M1-002"),
		("item:BOLT", "item", ""),
	]


def test_nothing_chosen_lists_nothing(site):
	assert build(site) == []


def test_a_filter_of_another_app_needs_a_bom(site):
	site.listed = [part("BOLT")]
	assert module.build(Filters(item_group="Fasteners", extra={"dyaco_no": "7"}), []) == []


def test_the_alternative_and_attachment_counts_are_per_part(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "NUT", 1)]
	site.alternatives = {"BOLT": ["BOLT-SS", "BOLT-ZN"]}
	bolt, nut = build(site, bom="BOM-M-001")
	assert (bolt.alternatives, bolt.attachments, nut.alternatives, nut.attachments) == (2, 1, 0, 0)


def test_on_demand_leaves_a_loading_row_under_each_node_that_can_open(site):
	site.boms["BOM-M-001"] = [
		line("1", "BOLT", 1),
		line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001"),
		line("3", "NUT", 1),
	]
	site.alternatives = {"BOLT": ["BOLT-SS"]}
	rows = module.build(Filters(bom="BOM-M-001"), [], on_demand=True)
	assert [(row.kind, row.item_code, row.indent) for row in rows] == [
		("line", "BOLT", 0),
		("placeholder", "", 1),
		("line", "MOTOR", 0),
		("placeholder", "", 1),
		("line", "NUT", 0),
	]
	assert rows[1].key == "placeholder:bom:BOM-M-001/line:1" and rows[1].parent_key == rows[0].key


def test_on_demand_with_a_search_finds_a_part_inside_a_sub_bom_with_the_lines_above_it(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001")]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2)]
	rows = module.build(Filters(bom="BOM-M-001", search="nut"), [], on_demand=True)
	assert [(row.kind, row.item_code, row.indent, row.qty) for row in rows] == [
		("line", "MOTOR", 0, 2),
		("line", "NUT", 1, 4),
	]


def test_children_of_a_machine_are_the_lines_of_its_default_bom(site):
	site.machines = {"M1": "BOM-M1-002"}
	site.boms["BOM-M1-002"] = [line("1", "BOLT", 4), line("2", "OLD", 1)]
	node = {"key": "item:M1", "kind": "machine", "item_code": "M1", "indent": 0}
	rows = module.children(node, Filters(item_group="Machines", search="zzz"), [])
	# Item Group and Search chose the machine; they do not cut what is under it. Disabled stays off.
	assert [(row.item_code, row.indent, row.qty, row.parent_key) for row in rows] == [
		("BOLT", 1, 4, "item:M1")
	]


def test_children_of_a_line_with_a_sub_bom_scale_by_the_lines_stock_quantity(site):
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2)]
	node = {
		"key": "bom:M/line:2",
		"kind": "line",
		"item_code": "MOTOR",
		"indent": 0,
		"bom": "BOM-MOTOR-001",
		"qty": 1,
		"stock_qty": 5,
	}
	# 1 Box of 5 motors, 2 nuts each.
	assert shown(module.children(node, Filters(), [])) == [("NUT", 1, 10)]


def test_children_then_list_the_alternatives_of_the_part_each_a_leaf(site):
	site.alternatives = {"BOLT": ["BOLT-SS"], "BOLT-SS": ["BOLT"]}
	site.items["BOLT-SS"] = part("BOLT-SS")
	node = {"key": "bom:M/line:1", "kind": "line", "item_code": "BOLT", "indent": 0}
	rows = module.children(node, Filters(), [])
	assert [(row.key, row.kind, row.indent, row.alternatives) for row in rows] == [
		("alt:bom:M/line:1/BOLT-SS", "alternative", 1, 0)
	]


def test_a_user_who_may_not_read_boms_is_stopped_before_anything_is_read(site):
	site.frappe.has_permission.side_effect = PermissionError
	with pytest.raises(PermissionError):
		build(site, bom="BOM-M-001")
	site.frappe.has_permission.assert_called_with("BOM", "read", doc="BOM-M-001", throw=True)


# A compare, worked out by hand. BOM-M-001 is the older BOM, BOM-M-002 the one chosen.
#   BOLT   4 -> 6   changed (old Qty 4)
#   NUT    2 -> 2   same
#   MOTOR  (new) 1  added
#   WASHER 8 (gone) removed
def compare_site(site):
	site.items["WASHER"] = part("WASHER")
	site.boms["BOM-M-001"] = [line("o1", "BOLT", 4), line("o2", "NUT", 2), line("o4", "WASHER", 8)]
	site.boms["BOM-M-002"] = [line("n1", "BOLT", 6), line("n2", "NUT", 2), line("n3", "MOTOR", 1)]
	site.levels = {"WASHER": StockLevels(actual=200)}
	diff = {
		"added": [["items", {"name": "n3", "item_code": "MOTOR"}]],
		"removed": [["items", {"name": "o4", "item_code": "WASHER"}]],
		"row_changed": [("items", 0, "BOLT", [["qty", "4.000", "6.000"]])],
		"changed": [["quantity", "1.000", "2.000"]],
	}
	return mock.patch.object(module.compare, "read_diff", return_value=diff)


def compared(site, **filters):
	with compare_site(site):
		return module.build_compare(Filters(bom="BOM-M-002", compare_with="BOM-M-001", **filters), [])


def test_a_compare_lists_the_added_then_the_removed_then_the_changed_lines(site):
	rows = compared(site).rows
	assert [(row.item_code, row.change, row.qty) for row in rows] == [
		("MOTOR", "added", 1),
		("WASHER", "removed", 8),
		("BOLT", "changed", 6),
	]


def test_a_changed_line_carries_the_old_value_and_a_removed_line_is_the_older_boms(site):
	motor, washer, bolt = compared(site).rows
	assert bolt.previous == {"qty": 4}
	assert (motor.previous, washer.previous) == ({}, {})
	assert washer.key == "bom:BOM-M-001/line:o4" and washer.line_bom == "BOM-M-001"
	assert bolt.key == "bom:BOM-M-002/line:n1" and bolt.line_bom == "BOM-M-002"


def test_a_removed_line_still_shows_its_stock(site):
	washer = compared(site).rows[1]
	assert washer.stock == 200


def test_the_lines_that_did_not_change_come_last_and_only_when_asked_for(site):
	assert "NUT" not in [row.item_code for row in compared(site).rows]
	rows = compared(site, show_unchanged=True).rows
	assert [(row.item_code, row.change) for row in rows] == [
		("MOTOR", "added"),
		("WASHER", "removed"),
		("BOLT", "changed"),
		("NUT", ""),
	]


def test_search_cuts_the_lines_of_a_compare_like_any_other_lines(site):
	rows = compared(site, show_unchanged=True, search="nut").rows
	assert [row.item_code for row in rows] == ["NUT"]


def test_the_fields_of_the_bom_itself_that_differ_come_with_the_rows(site):
	assert compared(site).header == [("quantity", "1.000", "2.000")]


def test_build_gives_the_rows_of_a_compare_and_asks_for_no_loading_rows(site):
	with compare_site(site):
		rows = module.build(Filters(bom="BOM-M-002", compare_with="BOM-M-001"), [], on_demand=True)
	assert [row.kind for row in rows] == ["line", "line", "line"]


def test_the_user_must_be_able_to_read_both_boms(site):
	with compare_site(site):

		def refuse_the_older_bom(doctype, ptype, doc=None, **kw):
			if doc == "BOM-M-001":
				raise PermissionError

		site.frappe.has_permission.side_effect = refuse_the_older_bom
		with pytest.raises(PermissionError):
			module.build_compare(Filters(bom="BOM-M-002", compare_with="BOM-M-001"), [])

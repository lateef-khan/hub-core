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


def test_on_demand_with_a_search_leaves_a_loading_row_only_under_a_part_with_alternatives(site):
	site.boms["BOM-M-001"] = [
		line("1", "BOLT", 1),
		line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001"),
		line("3", "NUT", 1),
	]
	site.boms["BOM-MOTOR-001"] = [line("4", "NUT", 2)]
	site.alternatives = {"BOLT": ["BOLT-SS"], "MOTOR": ["MOTOR-2"]}
	rows = module.build(Filters(bom="BOM-M-001", search="name"), [], on_demand=True)
	# MOTOR has a sub-BOM, open already: its "Loading..." row is for the alternatives, and comes after the sub-BOM rows.
	assert [(row.kind, row.item_code, row.indent, row.alternatives_only) for row in rows] == [
		("line", "BOLT", 0, False),
		("placeholder", "", 1, True),
		("line", "MOTOR", 0, False),
		("line", "NUT", 1, False),
		("placeholder", "", 1, True),
		("line", "NUT", 0, False),
	]
	assert rows[4].parent_key == rows[2].key


def test_on_demand_without_a_filter_sends_loading_rows_that_load_everything_under_the_node(site):
	site.boms["BOM-M-001"] = [line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001")]
	site.alternatives = {"MOTOR": ["MOTOR-2"]}
	rows = module.build(Filters(bom="BOM-M-001"), [], on_demand=True)
	assert [(row.kind, row.alternatives_only) for row in rows] == [("line", False), ("placeholder", False)]


def test_children_with_alternatives_only_skip_the_sub_bom_that_is_open_already(site):
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2)]
	site.alternatives = {"MOTOR": ["MOTOR-2"]}
	site.items["MOTOR-2"] = part("MOTOR-2")
	node = {
		"key": "bom:M/line:2",
		"kind": "line",
		"item_code": "MOTOR",
		"indent": 0,
		"bom": "BOM-MOTOR-001",
		"stock_qty": 2,
	}
	rows = module.children(node, Filters(search="name"), [], alternatives_only=True)
	assert [(row.kind, row.item_code, row.indent) for row in rows] == [("alternative", "MOTOR-2", 1)]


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

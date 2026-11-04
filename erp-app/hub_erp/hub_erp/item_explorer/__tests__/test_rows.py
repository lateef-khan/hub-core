# License: MIT

from datetime import date
from unittest import mock

import pytest

from hub_erp.item_explorer import rows as module
from hub_erp.item_explorer.types.filters import Filters
from hub_erp.item_explorer.types.item_info import ItemInfo
from hub_erp.ordering.types.stock_levels import StockLevels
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
		# The BOMs that have a drawing.
		self.drawn = set()
		self.listed = []
		# The small pictures `read_attachments` sends for BOLT (4 files in all), the money columns the user may read, and
		# what `read_prices` answers: `{column id: {item code: price}}`.
		self.pictures = []
		self.price_columns = []
		self.prices = {}
		# The site's "Max rows per call".
		self.limit = 500
		# The parts whose stock was read, one list for each read.
		self.stock_reads = []
		# What was asked of the Item list: `(groups, texts, item_filters, sort_by, descending, start, limit)`.
		self.item_asks = []


SORT_ATTRIBUTES = {
	"item_code": "name",
	"item_name": "item_name",
	"item_group": "item_group",
	"brand": "brand",
	"stock_uom": "stock_uom",
}


def list_items(site, groups, texts, item_filters, sort_by, descending, start, limit):
	"""The Item list of the site: the parts in `site.listed`, sorted and cut as the database would."""
	site.item_asks.append((groups, texts, item_filters, sort_by, descending, start, limit))
	attribute = SORT_ATTRIBUTES[sort_by]
	ordered = sorted(site.listed, key=lambda item: (getattr(item, attribute), item.name), reverse=descending)
	return ordered[start : start + limit]


def read_stock(site, codes):
	site.stock_reads.append(list(codes))
	return {c: site.levels[c] for c in codes if c in site.levels}


def read_alternatives(site, codes):
	"""Item Alternative of the site, disabled ones too, as `items.ALTERNATIVES_QUERY`."""
	return {code: list(site.alternatives[code]) for code in codes if site.alternatives.get(code)}


def read_matching(site, codes, item_filters):
	"""The Items that pass the Filter button. The site knows one kind of filter, `["Item", field, "=", value]`."""
	return {
		code for code in codes if all(getattr(site.items[code], one[1]) == one[3] for one in item_filters)
	}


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
		mock.patch.object(module, "getdate", return_value=date(2026, 10, 20)),
		mock.patch.object(module, "line_fields", return_value=[{"fieldname": "dyaco_no"}]),
		mock.patch.object(module, "resolve_warehouse") as resolve,
		mock.patch.object(module, "read_lines", side_effect=lambda bom: site.boms[bom]),
		mock.patch.object(module, "read_bom_quantity", side_effect=lambda bom: site.bom_quantity.get(bom, 1)),
		mock.patch.object(
			module,
			"read_items",
			side_effect=lambda codes: {c: site.items.get(c) or part(c) for c in codes},
		),
		mock.patch.object(module, "list_items", side_effect=lambda *ask: list_items(site, *ask)),
		mock.patch.object(module, "count_items", side_effect=lambda *_ask: len(site.listed)),
		mock.patch.object(module.settings, "max_rows_per_call", side_effect=lambda: site.limit),
		mock.patch.object(module, "read_stock_levels", side_effect=lambda codes, _w: read_stock(site, codes)),
		mock.patch.object(
			module,
			"read_alternatives",
			side_effect=lambda codes: read_alternatives(site, codes),
		),
		mock.patch.object(
			module,
			"read_matching",
			side_effect=lambda codes, item_filters: read_matching(site, codes, item_filters),
		),
		mock.patch.object(
			module,
			"read_default_boms",
			side_effect=lambda codes: {c: site.machines[c] for c in codes if c in site.machines},
		),
		mock.patch.object(
			module, "boms_with_drawing", side_effect=lambda boms: {bom for bom in boms if bom in site.drawn}
		),
		mock.patch.object(
			module,
			"read_attachments",
			side_effect=lambda items: {"BOLT": (4, site.pictures)} if "BOLT" in items else {},
		),
		mock.patch.object(module.prices, "readable_columns", side_effect=lambda: site.price_columns),
		mock.patch.object(
			module.prices, "read_prices", side_effect=lambda columns, items, today, warehouse: site.prices
		),
	):
		resolve.return_value = StockWarehouse("Stores - TC", "Test Company", 2, 3)
		frappe.get_all.return_value = ["Machines", "Fasteners"]
		frappe.throw.side_effect = ValueError
		frappe.db.get_value.return_value = (1, 2)
		frappe.has_permission.return_value = True
		site.frappe = frappe
		yield site


def shown(rows):
	return [(row.item_code, row.indent, row.qty) for row in rows]


def top_rows(site, **filters):
	return module.page(Filters(**filters)).rows


def opened(site, bom):
	"""The rows of a BOM with every level open: text under Item Name that every part's name has."""
	return top_rows(site, bom=bom, columns={"item_name": "name"})


def test_a_bom_lists_its_lines_with_their_quantity_uom_and_dyaco_no(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4, dyaco_no="7"), line("2", "NUT", 2, uom="Box")]
	rows = top_rows(site, bom="BOM-M-001")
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
	bolt, nut = top_rows(site, bom="BOM-M-001")
	assert (bolt.stock, bolt.reserved, bolt.back_order, bolt.available, bolt.on_order) == (13, 4, 0, 9, 20)
	assert (nut.stock, nut.reserved, nut.back_order, nut.available, nut.on_order) == (2, 4, 2, -2, 7)


def test_a_part_with_no_bin_has_zero_stock(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4)]
	row = top_rows(site, bom="BOM-M-001")[0]
	assert (row.stock, row.reserved, row.back_order, row.available, row.on_order) == (0, 0, 0, 0, 0)


def test_a_sub_bom_opens_under_its_line_with_the_quantity_multiplied_down(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4), line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001")]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2), line("4", "BOLT", 3)]
	rows = opened(site, "BOM-M-001")
	# 2 motors x 2 nuts, and 2 motors x 3 bolts.
	assert shown(rows) == [("BOLT", 0, 4), ("MOTOR", 0, 2), ("NUT", 1, 4), ("BOLT", 1, 6)]
	assert rows[2].key == "bom:BOM-M-001/line:2/bom:BOM-MOTOR-001/line:3"


def test_a_sub_bom_that_makes_more_than_one_scales_its_lines_by_the_share_needed(site):
	site.boms["BOM-M-001"] = [line("2", "MOTOR", 5, bom_no="BOM-MOTOR-001")]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 8)]
	site.bom_quantity["BOM-MOTOR-001"] = 2
	# 5 motors from a BOM of 2 motors that uses 8 nuts: 5 / 2 x 8 = 20.
	assert shown(opened(site, "BOM-M-001")) == [("MOTOR", 0, 5), ("NUT", 1, 20)]


def test_a_sub_bom_under_a_line_in_another_uom_scales_by_the_lines_stock_quantity(site):
	site.boms["BOM-M-001"] = [line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001", uom="Box", stock_qty=20)]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 3)]
	# 2 Box of 10 motors each is 20 motors, and each motor uses 3 nuts: 60, as ERPNext's BOM Explorer shows.
	assert shown(opened(site, "BOM-M-001")) == [("MOTOR", 0, 2), ("NUT", 1, 60)]


def test_a_bom_that_contains_itself_is_opened_once(site):
	site.boms["BOM-M-001"] = [line("1", "MOTOR", 1, bom_no="BOM-M-001")]
	assert shown(opened(site, "BOM-M-001")) == [("MOTOR", 0, 1)]


def test_a_sub_bom_the_user_may_not_read_stays_closed(site):
	site.boms["BOM-M-001"] = [line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001")]
	site.frappe.has_permission.side_effect = lambda doctype, ptype, doc=None, **kw: doc != "BOM-MOTOR-001"
	assert shown(opened(site, "BOM-M-001")) == [("MOTOR", 0, 2)]


DISABLED_NO = [["Item", "disabled", "=", 0]]


def test_a_line_whose_item_fails_the_item_filters_is_left_out(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "OLD", 1)]
	assert [row.item_code for row in top_rows(site, bom="BOM-M-001")] == ["BOLT", "OLD"]
	rows = top_rows(site, bom="BOM-M-001", item_filters=DISABLED_NO)
	assert [row.item_code for row in rows] == ["BOLT"]


def lines_with(site, **columns):
	return [row.item_code for row in top_rows(site, bom="BOM-M-001", columns=columns)]


def test_text_under_a_heading_keeps_the_lines_whose_value_has_the_text_in_it_whatever_the_case(site):
	site.boms["BOM-M-001"] = [
		line("1", "BOLT", 1, dyaco_no="53-31, 9"),
		line("2", "NUT", 1, dyaco_no="7"),
		line("3", "MOTOR", 1),
	]
	assert lines_with(site, item_code="ut") == ["NUT"]
	assert lines_with(site, item_name="NAME") == ["BOLT", "NUT", "MOTOR"]
	assert lines_with(site, dyaco_no="53-31") == ["BOLT"]
	assert lines_with(site, dyaco_no="9") == ["BOLT"]


def test_a_line_must_pass_the_text_under_every_heading(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1, dyaco_no="7"), line("2", "NUT", 1, dyaco_no="7")]
	assert lines_with(site, item_code="o", dyaco_no="7") == ["BOLT"]
	assert lines_with(site, item_code="o", dyaco_no="8") == []


def test_the_name_on_the_bom_line_is_searched_when_the_item_has_none(site):
	site.items["BOLT"] = part("BOLT", item_name="")
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1, item_name="Hex bolt")]
	assert lines_with(site, item_name="hex") == ["BOLT"]


def test_a_line_that_does_not_match_stays_as_the_parent_of_one_that_does(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "MOTOR", 2, bom_no="BOM-MOTOR-001")]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2)]
	assert shown(top_rows(site, bom="BOM-M-001", columns={"item_name": "nut"})) == [
		("MOTOR", 0, 2),
		("NUT", 1, 4),
	]


def test_item_group_includes_the_groups_under_it(site):
	site.frappe.get_all.return_value = ["Spare Parts", "Fasteners"]
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "MOTOR", 1)]
	assert [row.item_code for row in top_rows(site, bom="BOM-M-001", item_group="Spare Parts")] == [
		"BOLT",
		"MOTOR",
	]
	site.frappe.get_all.return_value = ["Fasteners"]
	assert [row.item_code for row in top_rows(site, bom="BOM-M-001", item_group="Fasteners")] == ["BOLT"]


def test_without_a_bom_the_items_that_match_are_listed_and_one_with_a_default_bom_is_a_machine(site):
	site.listed = [part("M1", "Machines"), part("BOLT")]
	site.items.update({item.name: item for item in site.listed})
	site.machines = {"M1": "BOM-M1-002"}
	rows = top_rows(site, item_group="Machines")
	assert [(row.key, row.kind, row.bom) for row in rows] == [
		("item:BOLT", "item", ""),
		("item:M1", "machine", "BOM-M1-002"),
	]


def test_a_machine_whose_default_bom_has_a_drawing_says_so(site):
	site.listed = [part("M1", "Machines"), part("M2", "Machines"), part("BOLT")]
	site.items.update({item.name: item for item in site.listed})
	site.machines = {"M1": "BOM-M1-002", "M2": "BOM-M2-001"}
	site.drawn = {"BOM-M1-002"}
	assert [(row.item_code, row.drawing) for row in top_rows(site, item_group="Machines")] == [
		("BOLT", False),
		("M1", True),
		("M2", False),
	]


def test_a_line_with_a_sub_bom_that_has_a_drawing_says_so(site):
	site.boms["BOM-M-001"] = [line("1", "FRAME", 1, bom_no="BOM-FRAME-001"), line("2", "BOLT", 4)]
	site.items["FRAME"] = part("FRAME", "Machines")
	site.drawn = {"BOM-FRAME-001"}
	frame, bolt = top_rows(site, bom="BOM-M-001")
	assert (frame.drawing, bolt.drawing) == (True, False)
	assert frame.to_dict()["drawing"] is True


def test_the_alternative_count_and_the_attachments_are_per_part(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "NUT", 1)]
	site.alternatives = {"BOLT": ["BOLT-SS", "BOLT-ZN"]}
	site.pictures = [{"url": "/files/bolt.png", "name": "bolt.png", "image": True, "src": "/files/bolt.png"}]
	bolt, nut = top_rows(site, bom="BOM-M-001")
	assert (bolt.alternatives, bolt.attachment_count, bolt.attachments) == (2, 4, site.pictures)
	assert (nut.alternatives, nut.attachment_count, nut.attachments) == (0, 0, [])


def test_a_row_lists_its_alternatives_that_have_free_stock_the_most_first(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4), line("2", "NUT", 1)]
	site.items["BOLT-SS"] = part("BOLT-SS")
	site.items["BOLT-ZN"] = part("BOLT-ZN", stock_uom="Box")
	site.items["BOLT-CU"] = part("BOLT-CU")
	site.alternatives = {"BOLT": ["BOLT-CU", "BOLT-SS", "BOLT-ZN"]}
	# Available is Stock - Reserved: BOLT-CU has 3 - 3 = 0, so it is left out.
	site.levels = {
		"BOLT": StockLevels(actual=2, reserved=2),
		"BOLT-SS": StockLevels(actual=15, reserved=3),
		"BOLT-ZN": StockLevels(actual=20, reserved=0),
		"BOLT-CU": StockLevels(actual=3, reserved=3),
	}
	bolt, nut = top_rows(site, bom="BOM-M-001")
	assert bolt.alternatives_in_stock == [
		{"item_code": "BOLT-ZN", "item_name": "BOLT-ZN name", "stock_uom": "Box", "available": 20},
		{"item_code": "BOLT-SS", "item_name": "BOLT-SS name", "stock_uom": "Nos", "available": 12},
	]
	assert nut.alternatives_in_stock == []
	assert site.stock_reads == [["BOLT", "BOLT-CU", "BOLT-SS", "BOLT-ZN", "NUT"]]


def test_an_alternative_that_fails_the_item_filters_is_not_listed(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4)]
	site.items["BOLT-SS"] = part("BOLT-SS", disabled=True)
	site.alternatives = {"BOLT": ["BOLT-SS"]}
	assert top_rows(site, bom="BOM-M-001", item_filters=DISABLED_NO)[0].alternatives == 0


def test_a_disabled_alternative_is_never_offered_even_when_disabled_items_are_shown(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4)]
	site.items["BOLT-SS"] = part("BOLT-SS", disabled=True)
	site.alternatives = {"BOLT": ["BOLT-SS"]}
	site.levels = {"BOLT-SS": StockLevels(actual=15)}
	bolt = top_rows(site, bom="BOM-M-001")[0]
	assert (bolt.alternatives, bolt.alternatives_in_stock) == (1, [])


@pytest.mark.parametrize(
	"item_filter, other",
	[
		(["Item", "brand", "=", "Acme"], {"brand": "Other"}),
		(["Item", "item_group", "=", "Fasteners"], {"group": "Spare Parts"}),
	],
)
def test_a_brand_or_group_filter_does_not_hide_an_in_stock_alternative_of_another_brand_or_group(
	site, item_filter, other
):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 4)]
	site.items["BOLT"] = part("BOLT", brand="Acme")
	site.items["BOLT-SS"] = part("BOLT-SS", **other)
	site.alternatives = {"BOLT": ["BOLT-SS"]}
	site.levels = {"BOLT-SS": StockLevels(actual=15)}

	bolt = top_rows(site, bom="BOM-M-001", item_filters=[item_filter])[0]

	assert bolt.alternatives == 0
	assert bolt.alternatives_in_stock == [
		{"item_code": "BOLT-SS", "item_name": "BOLT-SS name", "stock_uom": "Nos", "available": 15},
	]


def test_a_money_column_is_a_field_of_every_row_that_has_a_price_and_blank_on_the_others(site):
	site.boms["BOM-M-001"] = [line("1", "BOLT", 1), line("2", "NUT", 1)]
	site.price_columns = ["price_a"]
	site.prices = {"price_a": {"BOLT": 2.5}}
	bolt, nut = top_rows(site, bom="BOM-M-001")
	assert bolt.to_dict()["price_a"] == 2.5
	assert "price_a" not in nut.to_dict()


def test_a_row_under_an_open_node_has_the_money_columns_too(site):
	site.machines = {"M1": "BOM-M1-002"}
	site.boms["BOM-M1-002"] = [line("1", "BOLT", 4)]
	site.price_columns = ["price_a"]
	site.prices = {"price_a": {"BOLT": 0.25}}
	node = {"key": "item:M1", "kind": "machine", "item_code": "M1", "indent": 0}
	assert [row.to_dict()["price_a"] for row in module.children(node, Filters())] == [0.25]


def test_children_of_a_machine_are_the_lines_of_its_default_bom(site):
	site.machines = {"M1": "BOM-M1-002"}
	site.boms["BOM-M1-002"] = [line("1", "BOLT", 4), line("2", "OLD", 1)]
	node = {"key": "item:M1", "kind": "machine", "item_code": "M1", "indent": 0}
	rows = module.children(
		node, Filters(item_group="Machines", columns={"item_name": "zzz"}, item_filters=DISABLED_NO)
	)
	# Item Group and the text under a heading chose the machine; they do not cut what is under it. The Item filters do.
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
	assert shown(module.children(node, Filters())) == [("NUT", 1, 10)]


def test_children_then_list_the_alternatives_of_the_part_each_a_leaf(site):
	site.alternatives = {"BOLT": ["BOLT-SS"], "BOLT-SS": ["BOLT"]}
	site.items["BOLT-SS"] = part("BOLT-SS")
	node = {"key": "bom:M/line:1", "kind": "line", "item_code": "BOLT", "indent": 0}
	rows = module.children(node, Filters())
	assert [(row.key, row.kind, row.indent, row.alternatives) for row in rows] == [
		("alt:bom:M/line:1/BOLT-SS", "alternative", 1, 0)
	]


def test_a_user_who_may_not_read_boms_is_stopped_before_anything_is_read(site):
	site.frappe.has_permission.side_effect = PermissionError
	with pytest.raises(PermissionError):
		top_rows(site, bom="BOM-M-001")
	site.frappe.has_permission.assert_called_with("BOM", "read", doc="BOM-M-001", throw=True)


def many_parts(site, count=5):
	"""`count` parts, P1 to P<count>, with names that sort the other way round: P1 is "E", P2 is "D"..."""
	site.listed = [part(f"P{n}", item_name=chr(ord("F") - n)) for n in range(1, count + 1)]
	site.items.update({item.name: item for item in site.listed})


def page(site, start=0, page_length=None, sort_by=None, sort_order="asc", **filters):
	return module.page(Filters(**filters), start, page_length, sort_by, sort_order)


def test_with_nothing_chosen_a_page_lists_every_item_and_counts_them_all(site):
	many_parts(site)
	found = page(site, page_length=2)
	assert [row.item_code for row in found.rows] == ["P1", "P2"]
	assert (found.total, found.next_start, found.expanded) == (5, 2, False)
	# Nothing chosen is no filter: every group, no text, no Item filter.
	assert site.item_asks == [(None, {}, [], "item_code", False, 0, 2)]


def test_the_next_pages_go_on_where_the_last_stopped_and_the_last_has_no_next_start(site):
	many_parts(site)
	second = page(site, start=2, page_length=2)
	last = page(site, start=4, page_length=2)
	assert [row.item_code for row in second.rows] == ["P3", "P4"] and second.next_start == 4
	assert [row.item_code for row in last.rows] == ["P5"] and last.next_start is None
	assert page(site, start=9, page_length=2).rows == []


def test_the_page_length_is_cut_to_the_sites_limit_and_a_missing_one_is_the_limit(site):
	many_parts(site)
	site.limit = 3
	assert len(page(site, page_length=1000).rows) == 3
	assert len(page(site).rows) == 3
	assert len(page(site, page_length=0).rows) == 1


def test_a_page_is_sorted_by_the_column_the_server_can_sort(site):
	many_parts(site)
	assert [row.item_code for row in page(site, sort_by="item_name").rows] == ["P5", "P4", "P3", "P2", "P1"]
	rows = page(site, page_length=2, sort_by="item_name", sort_order="DESC").rows
	assert [row.item_code for row in rows] == ["P1", "P2"]
	assert site.item_asks[-1][3:5] == ("item_name", True)


@pytest.mark.parametrize("sort_by", ["stock", "available", "alternatives", "item_name; DROP TABLE tabItem"])
def test_a_page_refuses_a_column_the_server_can_not_sort_by(site, sort_by):
	many_parts(site)
	with pytest.raises(ValueError):
		page(site, sort_by=sort_by)
	assert site.item_asks == []


def test_a_page_refuses_an_order_that_is_not_asc_or_desc(site):
	with pytest.raises(ValueError):
		page(site, sort_order="sideways")


def test_a_page_passes_the_group_the_text_and_the_item_filters_to_the_item_list(site):
	many_parts(site)
	page(site, item_group="Fasteners", columns={"item_name": "bolt"}, item_filters=DISABLED_NO)
	assert site.item_asks == [
		(frozenset({"Machines", "Fasteners"}), {"item_name": "bolt"}, DISABLED_NO, "item_code", False, 0, 500)
	]


def test_stock_is_worked_out_only_for_the_parts_of_the_page(site):
	many_parts(site, 9)
	site.levels = {"P3": StockLevels(actual=7, reserved=2, ordered=1), "P9": StockLevels(actual=1)}
	found = page(site, start=2, page_length=2)
	assert site.stock_reads == [["P3", "P4"]]
	assert [(row.item_code, row.stock, row.available, row.on_order) for row in found.rows] == [
		("P3", 7, 5, 1),
		("P4", 0, 0, 0),
	]


def test_a_row_says_it_can_open_when_it_is_a_machine_or_has_alternatives(site):
	many_parts(site, 3)
	site.machines = {"P1": "BOM-P1-001"}
	site.alternatives = {"P2": ["P3"]}
	assert [(row.item_code, row.has_children) for row in page(site).rows] == [
		("P1", True),
		("P2", True),
		("P3", False),
	]


def test_a_page_has_no_loading_rows(site):
	many_parts(site, 2)
	site.machines = {"P1": "BOM-P1-001"}
	assert [row.kind for row in page(site).rows] == ["machine", "item"]


def test_text_under_the_heading_of_a_bom_item_field_without_a_bom_gives_an_empty_page(site):
	many_parts(site)
	found = module.page(Filters(columns={"dyaco_no": "7"}), 0, None)
	assert (found.rows, found.total, found.next_start) == ([], 0, None)
	assert site.item_asks == []


def test_a_page_stops_a_user_who_may_not_read_boms_before_it_lists(site):
	many_parts(site)
	site.frappe.has_permission.side_effect = PermissionError
	with pytest.raises(PermissionError):
		page(site)
	assert site.item_asks == []


def test_a_bom_page_lists_the_lines_in_the_boms_order_with_their_sub_bom_marked_to_open(site):
	site.boms["BOM-M-001"] = [
		line("1", "NUT", 2),
		line("2", "MOTOR", 1, bom_no="BOM-MOTOR-001"),
		line("3", "BOLT", 4),
	]
	site.alternatives = {"BOLT": ["BOLT-SS"]}
	found = page(site, bom="BOM-M-001")
	assert shown(found.rows) == [("NUT", 0, 2), ("MOTOR", 0, 1), ("BOLT", 0, 4)]
	assert [row.has_children for row in found.rows] == [False, True, True]
	assert (found.total, found.next_start, found.expanded) == (3, None, False)


def test_a_bom_page_is_cut_to_the_page_length_and_reads_stock_for_those_lines_only(site):
	site.boms["BOM-M-001"] = [line(str(n), code, n) for n, code in enumerate(["NUT", "BOLT", "MOTOR"], 1)]
	found = page(site, page_length=2, bom="BOM-M-001")
	assert [row.item_code for row in found.rows] == ["NUT", "BOLT"]
	assert (found.total, found.next_start) == (3, 2)
	assert site.stock_reads == [["BOLT", "NUT"]]
	assert [row.item_code for row in page(site, start=2, page_length=2, bom="BOM-M-001").rows] == ["MOTOR"]


def test_a_bom_page_can_be_sorted_by_a_column_of_the_item(site):
	site.boms["BOM-M-001"] = [line("1", "NUT", 2), line("2", "BOLT", 1), line("3", "MOTOR", 3)]
	assert [row.item_code for row in page(site, sort_by="item_code", bom="BOM-M-001").rows] == [
		"BOLT",
		"MOTOR",
		"NUT",
	]
	desc = page(site, page_length=2, sort_by="item_group", sort_order="desc", bom="BOM-M-001")
	# MOTOR is in Spare Parts, which sorts after Fasteners; NUT and BOLT keep the BOM's order.
	assert [row.item_code for row in desc.rows] == ["MOTOR", "NUT"]


def test_a_bom_page_with_text_under_a_heading_pages_the_top_lines_and_keeps_the_matches_below_each(site):
	site.boms["BOM-M-001"] = [
		line("1", "MOTOR", 2, bom_no="BOM-MOTOR-001"),
		line("2", "BOLT", 1, bom_no="BOM-BOLT-001"),
		line("3", "OLD", 1),
	]
	site.boms["BOM-MOTOR-001"] = [line("4", "NUT", 2)]
	site.boms["BOM-BOLT-001"] = [line("5", "NUT", 3)]
	first = page(site, page_length=1, bom="BOM-M-001", columns={"item_name": "nut"})
	assert shown(first.rows) == [("MOTOR", 0, 2), ("NUT", 1, 4)]
	assert (first.total, first.next_start, first.expanded) == (2, 1, True)
	assert shown(page(site, start=1, page_length=1, bom="BOM-M-001", columns={"item_name": "nut"}).rows) == [
		("BOLT", 0, 1),
		("NUT", 1, 3),
	]


def test_in_a_bom_page_with_text_under_a_heading_a_row_opens_only_to_its_alternatives_because_the_sub_boms_are_open(
	site,
):
	site.boms["BOM-M-001"] = [
		line("1", "MOTOR", 2, bom_no="BOM-MOTOR-001"),
		line("2", "BOLT", 1),
	]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2)]
	site.alternatives = {"MOTOR": ["MOTOR-2"], "BOLT": ["BOLT-SS"]}
	found = page(site, bom="BOM-M-001", columns={"item_name": "name"})
	# MOTOR's sub-BOM is open below it. NUT has nothing to open; BOLT opens to its alternatives as in any page.
	assert [(row.item_code, row.has_children, row.alternatives_only) for row in found.rows] == [
		("MOTOR", True, True),
		("NUT", False, False),
		("BOLT", True, False),
	]
	# Without a filter the sub-BOM is not open: MOTOR opens to its BOM and alternatives.
	plain = page(site, bom="BOM-M-001")
	assert [(row.item_code, row.has_children, row.alternatives_only) for row in plain.rows] == [
		("MOTOR", True, False),
		("BOLT", True, False),
	]


def test_in_a_bom_page_with_text_under_a_heading_a_row_with_no_matches_below_it_still_opens_to_its_sub_bom(
	site,
):
	site.boms["BOM-M-001"] = [line("1", "MOTOR", 2, bom_no="BOM-MOTOR-001"), line("2", "BOLT", 1)]
	site.boms["BOM-MOTOR-001"] = [line("3", "NUT", 2)]
	found = page(site, bom="BOM-M-001", columns={"item_name": "motor"})
	assert [(row.item_code, row.has_children, row.alternatives_only) for row in found.rows] == [
		("MOTOR", True, False)
	]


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
	both = module.children(node, Filters(columns={"item_name": "name"}))
	assert [(row.kind, row.item_code, row.indent) for row in both] == [
		("line", "NUT", 1),
		("alternative", "MOTOR-2", 1),
	]
	rows = module.children(node, Filters(columns={"item_name": "name"}), alternatives_only=True)
	assert [(row.kind, row.item_code, row.indent) for row in rows] == [("alternative", "MOTOR-2", 1)]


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
		return module.build_compare(Filters(bom="BOM-M-002", compare_with="BOM-M-001", **filters))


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
	with compare_site(site):
		washer = module.page(Filters(bom="BOM-M-002", compare_with="BOM-M-001")).rows[1]
	assert washer.stock == 200


def test_a_line_that_is_the_same_in_both_boms_is_not_listed(site):
	assert "NUT" not in [row.item_code for row in compared(site).rows]


def test_text_under_a_heading_cuts_the_lines_of_a_compare_like_any_other_lines(site):
	rows = compared(site, columns={"item_name": "bolt"}).rows
	assert [row.item_code for row in rows] == ["BOLT"]


def test_the_fields_of_the_bom_itself_that_differ_come_with_the_rows(site):
	assert compared(site).header == [("quantity", "1.000", "2.000")]


def test_the_user_must_be_able_to_read_both_boms(site):
	with compare_site(site):

		def refuse_the_older_bom(doctype, ptype, doc=None, **kw):
			if doc == "BOM-M-001":
				raise PermissionError

		site.frappe.has_permission.side_effect = refuse_the_older_bom
		with pytest.raises(PermissionError):
			module.build_compare(Filters(bom="BOM-M-002", compare_with="BOM-M-001"))


def test_a_compare_page_holds_all_the_rows_and_nothing_opens_under_them(site):
	site.alternatives = {"BOLT": ["NUT"]}
	with compare_site(site):
		found = module.page(Filters(bom="BOM-M-002", compare_with="BOM-M-001"))
	assert [row.change for row in found.rows] == ["added", "removed", "changed"]
	assert (found.total, found.next_start, found.expanded) == (3, None, True)
	assert not any(row.has_children for row in found.rows)
	assert found.header == [("quantity", "1.000", "2.000")]


def test_a_compare_larger_than_a_page_comes_a_page_at_a_time_in_its_order_with_the_counts_of_all_pages(site):
	pages = []
	start = 0
	with compare_site(site):
		while start is not None:
			found = module.page(Filters(bom="BOM-M-002", compare_with="BOM-M-001"), start, 2)
			pages.append(found)
			start = found.next_start
	assert [[(row.item_code, row.change) for row in found.rows] for found in pages] == [
		[("MOTOR", "added"), ("WASHER", "removed")],
		[("BOLT", "changed")],
	]
	assert [(found.total, found.next_start) for found in pages] == [(3, 2), (3, None)]
	counts = {"added": 1, "removed": 1, "changed": 1}
	assert [found.changes for found in pages] == [counts, counts]
	assert site.stock_reads == [["MOTOR", "WASHER"], ["BOLT"]]


def test_a_compare_page_is_cut_to_the_sites_limit(site):
	site.limit = 2
	with compare_site(site):
		found = module.page(Filters(bom="BOM-M-002", compare_with="BOM-M-001"), [], page_length=50)
	assert [row.item_code for row in found.rows] == ["MOTOR", "WASHER"]
	assert (found.total, found.next_start) == (3, 2)


def test_a_compare_counts_the_lines_of_each_kind(site):
	assert compared(site).changes == {"added": 1, "removed": 1, "changed": 1}


def test_a_bom_can_not_be_compared_with_itself(site):
	with compare_site(site), pytest.raises(ValueError):
		module.page(Filters(bom="BOM-M-002", compare_with="BOM-M-002"))


def test_compare_with_alone_is_a_plain_page_of_the_items(site):
	site.listed = [site.items["BOLT"]]
	found = module.page(Filters(compare_with="BOM-M-001"))
	assert [row.item_code for row in found.rows] == ["BOLT"] and not found.header

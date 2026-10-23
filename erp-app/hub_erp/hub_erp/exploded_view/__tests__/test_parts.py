# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.exploded_view import api, parts

TODAY = date(2026, 10, 21)
UOMS = {"BOLT": "Nos", "OIL": "Nos"}


def price(code, rate, **values):
	return {
		"item_code": code,
		"price_list_rate": rate,
		"currency": "USD",
		"uom": None,
		"valid_from": None,
		"valid_upto": None,
		"min_qty": 0,
		**values,
	}


def test_the_latest_valid_from_that_holds_today_is_the_price():
	rows = [
		price("BOLT", 1.0, valid_from=date(2026, 1, 1)),
		price("BOLT", 1.5, valid_from=date(2026, 6, 1)),
		price("BOLT", 2.0, valid_from=date(2027, 1, 1)),
	]
	assert parts.pick_prices(rows, UOMS, TODAY) == {"BOLT": {"price": 1.5, "currency": "USD"}}


def test_a_price_that_has_ended_is_not_a_price():
	rows = [price("BOLT", 1.0, valid_upto=date(2026, 10, 20))]
	assert parts.pick_prices(rows, UOMS, TODAY) == {}


def test_a_price_that_ends_today_still_holds():
	rows = [price("BOLT", 1.0, valid_upto=TODAY)]
	assert parts.pick_prices(rows, UOMS, TODAY) == {"BOLT": {"price": 1.0, "currency": "USD"}}


def test_a_row_with_no_dates_holds_but_a_dated_one_wins():
	rows = [price("BOLT", 9.0), price("BOLT", 1.5, valid_from=date(2026, 6, 1))]
	assert parts.pick_prices(rows, UOMS, TODAY)["BOLT"]["price"] == 1.5


def test_a_quantity_break_is_not_the_price_of_one():
	rows = [price("BOLT", 0.8, min_qty=100), price("BOLT", 1.0, min_qty=1)]
	assert parts.pick_prices(rows, UOMS, TODAY)["BOLT"]["price"] == 1.0


def test_only_a_price_in_the_stock_uom_counts():
	rows = [price("OIL", 40.0, uom="Box"), price("OIL", 4.0, uom="Nos")]
	assert parts.pick_prices(rows, UOMS, TODAY)["OIL"]["price"] == 4.0


def test_a_zero_price_is_a_price():
	assert parts.pick_prices([price("BOLT", 0)], UOMS, TODAY) == {"BOLT": {"price": 0.0, "currency": "USD"}}


@pytest.fixture
def site():
	with (
		mock.patch.object(parts, "frappe") as frappe,
		mock.patch.object(parts, "read_stock_levels") as levels,
		mock.patch.object(parts, "resolve_warehouse") as warehouse,
	):
		warehouse.return_value = SimpleNamespace(name="Stores - TC")
		frappe.db.get_single_value.return_value = "Standard Selling"

		item_prices = [price("BOLT", 1.25)]

		def get_list(doctype, filters, **kwargs):
			if doctype == parts.ITEM:
				return [{"name": "BOLT", "stock_uom": "Nos"}, {"name": "NUT", "stock_uom": "Nos"}]
			unset = [field for field, value in filters.items() if value == ["is", "not set"]]
			return [row for row in item_prices if not any(row.get(field) for field in unset)]

		frappe.get_list.side_effect = get_list
		levels.return_value = {"BOLT": SimpleNamespace(actual=8.0, reserved=2.0)}
		yield SimpleNamespace(frappe=frappe, levels=levels, warehouse=warehouse, item_prices=item_prices)


def test_a_part_with_stock_and_a_price_comes_with_both(site):
	info = parts.read_part_info(["BOLT"], TODAY)["BOLT"]
	assert (info["price"], info["currency"], info["price_list"]) == (1.25, "USD", "Standard Selling")
	assert (info["actual"], info["reserved"], info["available"], info["warehouse"]) == (
		8.0,
		2.0,
		6.0,
		"Stores - TC",
	)


def test_a_part_with_no_bin_and_no_price_has_zero_stock_and_no_price(site):
	info = parts.read_part_info(["NUT"], TODAY)["NUT"]
	assert info["price"] is None
	assert (info["actual"], info["available"]) == (0.0, 0.0)


def test_a_customer_supplier_or_batch_price_is_not_the_parts_price(site):
	site.item_prices += [
		price("BOLT", 0.90, customer="ACME", valid_from=date(2026, 6, 1)),
		price("BOLT", 0.80, supplier="BOLTCO", valid_from=date(2026, 6, 1)),
		price("BOLT", 0.70, batch_no="B-001", valid_from=date(2026, 6, 1)),
	]
	assert parts.read_part_info(["BOLT"], TODAY)["BOLT"]["price"] == 1.25


def test_a_user_who_may_not_read_prices_still_gets_the_stock(site):
	site.frappe.has_permission.side_effect = lambda doctype, *args, **kwargs: doctype != parts.ITEM_PRICE
	info = parts.read_part_info(["BOLT"], TODAY)["BOLT"]
	assert (info["price"], info["price_hidden"], info["available"]) == (None, True, 6.0)


def test_free_stock_is_never_below_zero(site):
	site.levels.return_value = {"BOLT": SimpleNamespace(actual=1.0, reserved=4.0)}
	assert parts.read_part_info(["BOLT"], TODAY)["BOLT"]["available"] == 0.0


def test_a_code_the_user_may_not_read_is_left_out(site):
	assert "GHOST" not in parts.read_part_info(["BOLT", "GHOST"], TODAY)


def test_no_codes_need_no_call(site):
	assert parts.read_part_info([], TODAY) == {}
	site.frappe.get_list.assert_not_called()


def test_the_call_takes_the_codes_as_json_text():
	with mock.patch.object(api.parts, "read_part_info", return_value={}) as read:
		api.get_part_info('["A", "B"]')
	api.frappe.parse_json.assert_called_once_with('["A", "B"]')
	assert read.call_args.args[0] is api.frappe.parse_json.return_value


@pytest.fixture
def drawings():
	"""Two drawings: GT85's names BOM-GT85, the other's has no BOM of its own and its Item has no default one.
	The BOM-GT85 line of BOLT has callouts 7 and 8 (and a second line with 7), the drawing has hotspots 7 and 9.
	A third record, BARE, also names BOM-GT85 but has no PDF."""
	with (
		mock.patch.object(parts, "frappe") as frappe,
		mock.patch.object(parts, "get_default_bom", return_value=None),
		mock.patch.object(parts.settings, "callout_field", return_value="dyaco_no"),
	):
		frappe.get_list.side_effect = exploded_views(
			[
				{"name": "BARE", "title": "BARE", "item": "GT85", "bom": "BOM-GT85", "drawing": None},
				{"name": "F63", "title": "F63", "item": "F63", "bom": None, "drawing": "/files/f63.pdf"},
				{
					"name": "GT85",
					"title": "GT85",
					"item": "GT85",
					"bom": "BOM-GT85",
					"drawing": "/files/gt85.pdf",
				},
			]
		)

		frappe.get_all.side_effect = gt85_rows(["7", " 8 ", "7", None], ["7", "9"])
		yield frappe


def exploded_views(records):
	"""A `get_list` over `records` that keeps the rows matching its `filters` (a value, or `["is", "set"]`)."""

	def matches(record, filters):
		return all(
			bool(record[field]) if value == ["is", "set"] else record[field] == value
			for field, value in filters.items()
		)

	def get_list(doctype, filters=None, fields=(), **kwargs):
		return [
			{field: record[field] for field in fields} for record in records if matches(record, filters or {})
		]

	return get_list


def gt85_rows(numbers, drawn, default_boms=()):
	"""A `get_all` with BOM-GT85's BOLT lines carrying `numbers`, drawing GT85's hotspots for `drawn`, and the default
	BOMs `default_boms` (`(item, bom)` pairs)."""

	def get_all(doctype, **kwargs):
		if doctype == parts.BOM:
			return [{"item": item, "name": bom} for item, bom in default_boms]
		if doctype == parts.BOM_ITEM:
			return [{"parent": "BOM-GT85", "dyaco_no": number} for number in numbers]
		return [{"parent": "GT85", "callout_number": number} for number in drawn]

	return get_all


def test_a_part_is_on_the_drawings_whose_bom_has_it_with_a_hotspot_for_its_number(drawings):
	assert parts.drawings_for_part("BOLT") == [
		{"view": "GT85", "title": "GT85", "item": "GT85", "callouts": ["7"]}
	]


def test_the_callouts_are_the_boms_numbers_once_each_in_the_boms_order(drawings):
	drawings.get_all.side_effect = gt85_rows(["9", "7", "9"], ["7", "9"])
	assert parts.drawings_for_part("BOLT")[0]["callouts"] == ["9", "7"]


def test_a_bom_number_with_a_tilde_and_a_leading_zero_is_on_the_drawing_that_prints_it_with_neither(drawings):
	drawings.get_all.side_effect = gt85_rows(["43~01"], ["43-1"])
	assert parts.drawings_for_part("BOLT")[0]["callouts"] == ["43-1"]


def test_no_drawing_shows_a_part_when_the_site_has_no_callout_field(drawings):
	with mock.patch.object(parts.settings, "callout_field", return_value=""):
		assert parts.drawings_for_part("BOLT") == []


def test_a_part_whose_numbers_have_no_hotspot_is_on_no_drawing(drawings):
	drawings.get_all.side_effect = gt85_rows(["8"], ["7", "9"])
	assert parts.drawings_for_part("BOLT") == []


def test_a_user_who_may_not_read_drawings_gets_none_and_no_error(drawings):
	drawings.has_permission.return_value = False
	drawings.db.get_value.return_value = "GT85"
	assert parts.drawings_for_part("BOLT") == []
	assert parts.drawings_for_bom("BOM-GT85") == []
	drawings.get_list.assert_not_called()


def test_a_record_with_no_pdf_is_on_no_part_link(drawings):
	def get_all(doctype, **kwargs):
		if doctype == parts.BOM:
			return []
		if doctype == parts.BOM_ITEM:
			return [{"parent": "BOM-GT85", "dyaco_no": "7"}]
		return [{"parent": parent, "callout_number": "7"} for parent in kwargs["filters"]["parent"][1]]

	drawings.get_all.side_effect = get_all
	assert parts.drawings_for_part("BOLT") == [
		{"view": "GT85", "title": "GT85", "item": "GT85", "callouts": ["7"]}
	]


def test_a_bom_has_the_drawings_that_name_it(drawings):
	drawings.db.get_value.return_value = "GT85"
	assert parts.drawings_for_bom("BOM-GT85") == [{"view": "GT85", "title": "GT85"}]


def test_a_drawing_with_no_bom_of_its_own_belongs_to_its_items_default_bom(drawings):
	drawings.db.get_value.return_value = "F63"
	with mock.patch.object(parts, "get_default_bom", return_value="BOM-F63-DEFAULT"):
		assert parts.drawings_for_bom("BOM-F63-DEFAULT") == [{"view": "F63", "title": "F63"}]


def test_a_default_bom_the_bom_query_finds_needs_no_call_per_drawing(drawings):
	drawings.db.get_value.return_value = "F63"
	drawings.get_all.side_effect = gt85_rows([], [], default_boms=[("F63", "BOM-F63")])
	assert parts.drawings_for_bom("BOM-F63") == [{"view": "F63", "title": "F63"}]
	parts.get_default_bom.assert_not_called()


def test_the_boms_with_a_drawing_are_found_for_all_of_them_at_once(drawings):
	views = [
		{"name": "GT85", "title": "GT85", "item": "GT85", "bom": "BOM-GT85"},
		{"name": "F63", "title": "F63", "item": "F63", "bom": None},
	]

	def get_all(doctype, **kwargs):
		assert doctype == parts.BOM
		if kwargs["fields"] == ["item"]:
			return [{"item": "GT85"}, {"item": "F63"}]
		return [{"item": "F63", "name": "BOM-F63-DEFAULT"}]

	drawings.get_all.side_effect = get_all
	drawings.get_list.side_effect = lambda *_ask, **_kwargs: views
	found = parts.boms_with_drawing(["BOM-GT85", "BOM-F63-DEFAULT", "BOM-OTHER", "", "BOM-GT85"])
	assert found == {"BOM-GT85", "BOM-F63-DEFAULT"}


def test_no_bom_has_a_drawing_for_a_user_who_may_not_read_drawings(drawings):
	drawings.has_permission.return_value = False
	assert parts.boms_with_drawing(["BOM-GT85"]) == set()
	drawings.get_list.assert_not_called()


def test_no_boms_ask_nothing(drawings):
	assert parts.boms_with_drawing([]) == set()
	drawings.get_all.assert_not_called()

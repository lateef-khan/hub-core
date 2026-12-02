# License: MIT
"""What the viewer's panel shows about a part, and which drawings show a part.

The panel gets a part's price and stock from the ERP when a callout is picked, never from the drawing record: the
price is the Item Price in the Selling Settings price list that holds today, and the stock is the Bin quantity in the
stock warehouse of Buying Settings (every warehouse when none is set), the same count the Item Explorer uses.
"""

from datetime import date

import frappe
from erpnext.stock.get_item_details import get_default_bom

from hub_erp.exploded_view import rule, settings
from hub_erp.item_explorer.stock import read_stock_levels, resolve_warehouse

ITEM = "Item"
ITEM_PRICE = "Item Price"
SELLING_SETTINGS = "Selling Settings"
EXPLODED_VIEW = "Exploded View"
HOTSPOT = "Exploded View Hotspot"
BOM_ITEM = "BOM Item"
BOM = "BOM"
# The most parts one call answers: a callout names a few lines, so a larger call is a mistake.
MAX_PARTS = 100
PRICE_FIELDS = ("item_code", "price_list_rate", "currency", "uom", "valid_from", "valid_upto", "min_qty")


def pick_prices(rows, stock_uoms, today):
	"""The price of each part from its Item Price rows: `{item_code: {"price", "currency"}}`.

	A row counts when it holds on `today` (`valid_from` and `valid_upto` may be empty), has no quantity break above 1,
	and is in the part's stock UOM (or names none). Of those, the latest `valid_from` wins; with the same one, the
	row seen first. A part with no such row is not in the answer."""
	best: dict[str, tuple] = {}
	for row in rows:
		code = row["item_code"]
		if not _price_counts(row, stock_uoms.get(code), today):
			continue
		key = row.get("valid_from") or date.min
		if code not in best or key > best[code][0]:
			best[code] = (key, {"price": float(row["price_list_rate"]), "currency": row.get("currency")})
	return {code: found for code, (_key, found) in best.items()}


def _price_counts(row, stock_uom, today) -> bool:
	"""Whether an Item Price row is a part's price on `today`: in its stock UOM (or naming none), with no quantity break
	above 1, and holding on that day."""
	if row.get("uom") and row["uom"] != stock_uom:
		return False
	if (row.get("min_qty") or 0) > 1:
		return False

	start, end = row.get("valid_from"), row.get("valid_upto")
	return not ((start and start > today) or (end and end < today))


def read_part_info(item_codes: list[str], today) -> dict[str, dict]:
	"""For each code the user may read: `stock_uom`, `price` and `currency` (None with no price), `price_list`, and the
	stock `actual`, `reserved` and `available` (actual less reserved, never below 0) in `warehouse` (blank: every one).
	A user who may not read Item Prices gets no price and `price_hidden` true: the rest of the answer still holds."""
	codes = list(dict.fromkeys(item_codes))[:MAX_PARTS]
	if not codes:
		return {}
	frappe.has_permission(ITEM, "read", throw=True)
	stock_uoms = {
		row["name"]: row["stock_uom"]
		for row in frappe.get_list(ITEM, filters={"name": ["in", codes]}, fields=["name", "stock_uom"])
	}
	price_list = frappe.db.get_single_value(SELLING_SETTINGS, "selling_price_list") or ""
	prices = {}
	price_hidden = not frappe.has_permission(ITEM_PRICE, "read")
	if price_list and stock_uoms and not price_hidden:
		rows = frappe.get_list(
			ITEM_PRICE,
			filters={
				"item_code": ["in", list(stock_uoms)],
				"price_list": price_list,
				"selling": 1,
				"customer": ["is", "not set"],
				"supplier": ["is", "not set"],
				"batch_no": ["is", "not set"],
			},
			fields=list(PRICE_FIELDS),
			order_by="valid_from desc",
		)
		prices = pick_prices(rows, stock_uoms, today)
	warehouse = resolve_warehouse("")
	levels = read_stock_levels(list(stock_uoms), warehouse)
	info = {}
	for code, uom in stock_uoms.items():
		stock = levels.get(code)
		actual = stock.actual if stock else 0.0
		reserved = stock.reserved if stock else 0.0
		found = prices.get(code, {})
		info[code] = {
			"stock_uom": uom,
			"price": found.get("price"),
			"currency": found.get("currency"),
			"price_list": price_list,
			"price_hidden": price_hidden,
			"actual": actual,
			"reserved": reserved,
			"available": max(0.0, actual - reserved),
			"warehouse": warehouse.name if warehouse else "",
		}
	return info


def view_boms(views: list[dict]) -> dict[str, str]:
	"""The BOM each view's callouts name, `{view name: bom}`: its own, else its Item's default (a view with neither is
	left out). The default BOMs come from one query; an Item that has none there asks the ERP, which also tries the
	Item's template."""
	items = list({view["item"] for view in views if not view.get("bom")})
	defaults = {}
	if items:
		for row in frappe.get_all(
			BOM,
			filters={"item": ["in", items], "is_default": 1, "is_active": 1, "docstatus": 1},
			fields=["item", "name"],
		):
			defaults.setdefault(row["item"], row["name"])
		for item in items:
			if item not in defaults:
				defaults[item] = get_default_bom(item) or ""
	boms = {view["name"]: view.get("bom") or defaults[view["item"]] for view in views}
	return {name: bom for name, bom in boms.items() if bom}


def drawings_for_bom(bom: str) -> list[dict]:
	"""The drawings (with a PDF) the user may read whose BOM is `bom` (see `view_boms`): `[{"view", "title"}]`, by title."""
	if not frappe.has_permission(EXPLODED_VIEW, "read"):
		return []
	item = frappe.db.get_value(BOM, bom, "item")
	if not item:
		return []
	views = frappe.get_list(
		EXPLODED_VIEW,
		filters={"item": item, "drawing": ["is", "set"]},
		fields=["name", "title", "item", "bom"],
		order_by="title asc",
	)
	boms = view_boms(views)
	return [{"view": view["name"], "title": view["title"]} for view in views if boms.get(view["name"]) == bom]


def boms_with_drawing(boms: list[str]) -> set[str]:
	"""Which of `boms` have a drawing the user may read (see `drawings_for_bom`), for all of them in a few queries."""
	boms = [bom for bom in dict.fromkeys(boms) if bom]
	if not boms or not frappe.has_permission(EXPLODED_VIEW, "read"):
		return set()
	items = {
		row["item"]
		for row in frappe.get_all(BOM, filters={"name": ["in", boms]}, fields=["item"])
		if row["item"]
	}
	if not items:
		return set()
	views = frappe.get_list(
		EXPLODED_VIEW,
		filters={"item": ["in", list(items)], "drawing": ["is", "set"]},
		fields=["name", "title", "item", "bom"],
	)
	return set(view_boms(views).values()) & set(boms)


def drawings_for_part(item_code: str) -> list[dict]:
	"""The drawings that show `item_code`: `[{"view", "title", "callouts"}]`, by title. A drawing shows the part when a
	line of its BOM is the part and carries a callout number (the setting's field) that the drawing has a hotspot for.
	`callouts` are those numbers as the drawing writes them (a viewer flies to one), in the BOM's order."""
	field = settings.callout_field()
	if not field or not frappe.has_permission(EXPLODED_VIEW, "read"):
		return []
	views = frappe.get_list(
		EXPLODED_VIEW,
		filters={"drawing": ["is", "set"]},
		fields=["name", "title", "item", "bom"],
		order_by="title asc",
	)
	return drawings_showing(item_code, views, field)


def drawings_showing(item_code: str, views: list[dict], field: str) -> list[dict]:
	"""Which of `views` (`{"name", "title", "item", "bom"}`) show `item_code`, as `drawings_for_part` answers, with each
	view's `item`. `field` is the callout number's BOM Item field. The shop (`shop.py`) gives the views it may show."""
	boms = view_boms(views)
	if not boms:
		return []
	by_name = {view["name"]: view for view in views}
	lines = frappe.get_all(
		BOM_ITEM,
		filters={
			"parent": ["in", list(set(boms.values()))],
			"parenttype": BOM,
			"item_code": item_code,
		},
		fields=["parent", field],
		order_by="idx asc",
		parent_doctype=BOM,
	)
	numbers_by_bom: dict[str, dict] = {}
	for line in lines:
		number = rule.callout_key(line.get(field))
		if number:
			numbers_by_bom.setdefault(line["parent"], {})[number] = None
	wanted = {name: list(numbers_by_bom[bom]) for name, bom in boms.items() if bom in numbers_by_bom}
	if not wanted:
		return []
	# A hotspot may write its number another way than the BOM (`rule.match_key`), so each view's hotspots are read
	# whole and matched here.
	drawn: dict[tuple[str, str], str] = {}
	for row in frappe.get_all(
		HOTSPOT,
		filters={"parent": ["in", list(wanted)], "parenttype": EXPLODED_VIEW},
		fields=["parent", "callout_number"],
		parent_doctype=EXPLODED_VIEW,
	):
		drawn.setdefault((row["parent"], rule.match_key(row["callout_number"])), row["callout_number"])
	found = []
	for name, numbers in wanted.items():
		keys = [(name, rule.match_key(number)) for number in numbers]
		callouts = list(dict.fromkeys(drawn[key] for key in keys if key in drawn))
		if callouts:
			view = by_name[name]
			found.append({"view": name, "title": view["title"], "item": view["item"], "callouts": callouts})
	return found

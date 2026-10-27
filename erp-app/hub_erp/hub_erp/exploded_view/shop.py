# License: MIT
"""The shop's parts diagrams: an Exploded View shown to every visitor, guests too, on `/parts-diagram/<finished_good>`
(www/parts_diagram.py).

A drawing shows in the shop only when both of these say yes:
- staff ticked **Show in shop** on it (once its hotspots are checked), and
- its finished good is one the shop's finished good filter lists (`finished_good_filter.finished_good_setup`: Shop Finished Good Filter Settings,
  else the company app's hook): a default BOM, and the filter's conditions. The filter decides which finished goods may
  have a drawing in the shop; the box decides which drawings are ready. With no finished good filter, no drawing shows.
The site must also name the callout number's BOM Item field (Exploded View Settings): without it no callout names a part.

The calls here are for guests, so they read with no permission test, and they answer only what a visitor may see: the
drawing as the import's pictures, the motion PNG and the SVG (through `drawing_file`, never by the private file's address;
the source PDF is never sent or linked, as the viewer needs only the pictures), the callouts that
name a part, and each part's code, name, quantity in the finished good and shop page. Price, stock and the cart are Webshop's
own (`part_offers`), so Pricing Rules, "Hide Price for Guest" and the stock settings hold as on a part's page.
"""

import json
from urllib.parse import quote, urlencode

import frappe
from webshop.webshop.shopping_cart.product_info import get_product_info_for_website

from hub_erp.exploded_view import orientation, parts, settings, view
from hub_erp.shop import finished_good_filter

EXPLODED_VIEW = "Exploded View"
WEBSITE_ITEM = "Website Item"
FILE = "File"
FILE_METHOD = "/api/method/hub_erp.exploded_view.shop.drawing_file"
# The files a visitor may fetch: the field, and how the answer is sent.
# The SVG is sent as an attachment: an `<img>` still shows it, and a visitor who opens its address gets a file, not a page.
FILES = {
	"png": ("drawing_png", {"type": "download", "content_type": "image/png", "display_content_as": "inline"}),
	"svg": ("drawing_svg", {"type": "download", "content_type": "image/svg+xml"}),
}
# What a visitor gets of a BOM line.
LINE_FIELDS = ("item_code", "item_name", "qty", "uom")
HOTSPOT_FIELDS = ("callout_number", "x", "y", "w", "h", "anchors")
# The Webshop Settings the panel follows.
CART_SETTINGS = (
	"enabled",
	"show_price",
	"show_stock_availability",
	"allow_items_not_in_stock",
	"hide_price_for_guest",
	"enable_checkout",
	"show_contact_us_button",
)
# The most parts one `part_offers` call answers: a callout names a few lines, so a larger call is a mistake.
MAX_PARTS = 20


def page_url(finished_good: str, drawing: str | None = None, callout: str | None = None) -> str:
	"""The address of a finished good's drawing page: `/parts-diagram/<finished_good>`, with `?drawing=` to open one of several and
	`#<callout>` to fly to a callout."""
	url = f"/parts-diagram/{quote(str(finished_good), safe='')}"
	if drawing:
		url += "?" + urlencode({"drawing": drawing})
	return url + (f"#{quote(str(callout), safe='')}" if callout else "")


def parts_url(finished_good: str) -> str:
	"""The product list with the finished good ticked in the finished good filter: "All parts for this finished good"."""
	return "/all-products?" + urlencode(
		{"field_filters": json.dumps({"finished_good": [finished_good]}, separators=(",", ":"))}
	)


def file_url(name: str, kind: str) -> str:
	return f"{FILE_METHOD}?{urlencode({'view': name, 'kind': kind})}"


def shown_views(setup, finished_goods: list[str]) -> tuple[dict[str, str], list[dict]]:
	"""The finished goods of `finished goods` the filter lists (`{code: name}`), and the drawings of them the shop shows, by title:
	`[{"name", "title", "item", "bom", "drawing_png", "drawing_svg", "turn", "import_turn"}]`. A drawing with no motion PNG (not imported yet) is
	left out."""
	if not setup or not settings.callout_field():
		return {}, []
	scope = finished_good_filter.finished_goods_in_scope(setup, finished_goods)
	if not scope:
		return {}, []
	views = frappe.get_all(
		EXPLODED_VIEW,
		filters={"item": ["in", list(scope)], "show_in_shop": 1, "drawing_png": ["is", "set"]},
		fields=["name", "title", "item", "bom", "drawing_png", "drawing_svg", "turn", "import_turn"],
		order_by="title asc",
	)
	return scope, views


def _routes(codes) -> dict[str, str]:
	"""The shop page of each code that has a published Website Item: `{code: "/route"}`."""
	if not codes:
		return {}
	rows = frappe.get_all(
		WEBSITE_ITEM,
		filters={"item_code": ["in", list(codes)], "published": 1},
		fields=["item_code", "route"],
	)
	return {row["item_code"]: "/" + (row["route"] or "").lstrip("/") for row in rows}


def shop_view(finished_good: str, drawing: str | None = None) -> dict | None:
	"""The drawing page's view of `finished good`: the drawing `drawing` when the shop shows it, else the first the shop shows
	(by title), or None when the shop shows none. It is the shape the viewer reads (`view.read_view`), with only what a
	visitor may see:
	- `turn`: the degrees clockwise the viewer turns the page to stand it upright (`view.join_view`);
	- `drawing_png` and `drawing_svg`: the motion picture and the sharp drawing, through `drawing_file` (`drawing`, the
	  source PDF, is blank: the viewer draws the pictures);
	- `hotspots`: the callouts that name a BOM line, each line with `item_code`, `item_name`, `qty`, `uom` and `route`
	  (its shop page, blank when the part is not sold online);
	- `finished good`, `finished_good_name`, and `drawings`, every drawing of the finished good the shop shows (`{"view", "title"}`)."""
	scope, views = shown_views(finished_good_filter.finished_good_setup(), [finished_good])
	if not views:
		return None
	picked = next((row for row in views if row["name"] == drawing), views[0])
	joined = view.join_view(frappe.get_doc(EXPLODED_VIEW, picked["name"]), check=False)
	hotspots = [spot for spot in joined["hotspots"] if spot["lines"]]
	routes = _routes({line["item_code"] for spot in hotspots for line in spot["lines"]})
	return {
		"name": picked["name"],
		"title": joined["title"],
		"item": finished_good,
		"finished_good": finished_good,
		"finished_good_name": scope[finished_good],
		"drawing": "",
		"drawing_png": file_url(picked["name"], "png"),
		"drawing_svg": file_url(picked["name"], "svg") if picked["drawing_svg"] else "",
		"page_width": joined["page_width"],
		"page_height": joined["page_height"],
		"turn": joined["turn"],
		"bom": "",
		"callout_field": joined["callout_field"],
		"hotspots": [
			{
				**{key: spot.get(key) for key in HOTSPOT_FIELDS},
				"lines": [
					{
						**{key: line.get(key) for key in LINE_FIELDS},
						"route": routes.get(line["item_code"], ""),
					}
					for line in spot["lines"]
				],
			}
			for spot in hotspots
		],
		"drawings": [{"view": row["name"], "title": row["title"]} for row in views],
	}


@frappe.whitelist(allow_guest=True)
def drawing_file(view: str, kind: str = "png") -> None:
	"""The motion picture (`kind` "png") or the SVG ("svg") of a drawing the shop shows, for the page's viewer and the
	card above the product list. The source PDF is never sent. Only the file attached to the drawing's own record under that field is sent, so a
	private file of another record that someone typed into the field is never served. Anything else is "not found"."""
	field, response = FILES.get(kind, (None, None))
	finished_good = frappe.db.get_value(EXPLODED_VIEW, view, "item") if field else None
	_scope, views = (
		shown_views(finished_good_filter.finished_good_setup(), [finished_good])
		if finished_good
		else ({}, [])
	)
	url = next((row[field] for row in views if row["name"] == view), None)
	files = (
		frappe.get_all(
			FILE,
			filters={"file_url": url, "attached_to_doctype": EXPLODED_VIEW, "attached_to_name": view},
			pluck="name",
			limit=1,
		)
		if url
		else []
	)
	if not files:
		raise frappe.DoesNotExistError
	file = frappe.get_doc(FILE, files[0])
	frappe.local.response.update(
		{
			"filename": file.file_name or f"{view}.{kind}",
			"filecontent": file.get_content(encodings=()),
			**response,
		}
	)


@frappe.whitelist(allow_guest=True)
def shop_drawings(finished_goods) -> list[dict]:
	"""The drawing cards above the product list: for each picked finished good (in the order given) that has a drawing the
	shop shows, `{"finished_good", "finished_good_name", "title", "image", "turn", "url"}` (`turn`: the degrees clockwise the card
	turns the picture to stand it upright, as the drawing page does). A finished good with several drawings has one card,
	its first by title."""
	picked = frappe.parse_json(finished_goods or "[]")
	codes = [str(code) for code in (picked if isinstance(picked, list) else [])][
		: finished_good_filter.MAX_PICK
	]
	scope, views = shown_views(finished_good_filter.finished_good_setup(), codes)
	first = {}
	for row in views:
		first.setdefault(row["item"], row)
	return [
		{
			"finished_good": code,
			"finished_good_name": scope[code],
			"title": first[code]["title"],
			"image": file_url(first[code]["name"], "png"),
			"turn": orientation.effective(first[code]["turn"], first[code]["import_turn"]),
			"url": page_url(code),
		}
		for code in dict.fromkeys(codes)
		if code in first
	]


@frappe.whitelist(allow_guest=True)
def shop_drawings_for_part(item_code: str) -> dict[str, dict]:
	"""The "See it on the drawing" links on a part's page: `{finished good: {"title", "callouts", "url"}}` for each finished good
	the part fits whose drawing in the shop shows it (a callout with a hotspot). The first such drawing of a finished good,
	by title; `url` opens it at the part's first callout. A part that is not published has none."""
	setup = finished_good_filter.finished_good_setup()
	field = settings.callout_field()
	if not setup or not field or not frappe.db.exists(WEBSITE_ITEM, {"item_code": item_code, "published": 1}):
		return {}
	_scope, views = shown_views(setup, finished_good_filter.parents_of_part(item_code))
	links = {}
	for found in parts.drawings_showing(item_code, views, field):
		links.setdefault(
			found["item"],
			{
				"title": found["title"],
				"callouts": found["callouts"],
				"url": page_url(found["item"], found["view"], found["callouts"][0]),
			},
		)
	return links


def _offer(info: dict) -> dict:
	"""What the panel needs of one `get_product_info_for_website` answer."""
	price = info.get("price") or {}
	return {
		"price": price.get("formatted_price_sales_uom") or price.get("formatted_price") or None,
		"mrp": price.get("formatted_mrp") or None,
		"uom": info.get("sales_uom") or info.get("uom") or "",
		"in_stock": info.get("in_stock"),
		"on_backorder": bool(info.get("on_backorder")),
		"stock_qty": info.get("stock_qty"),
		"show_stock_qty": bool(info.get("show_stock_qty")),
		"in_cart": info.get("qty") or 0,
	}


def _product_info(code: str, guest: bool):
	"""Webshop's own answer for one part. A signed-in visitor's answer also reads their cart (the quantity already in
	it); when the cart cannot be read (a user with no customer), the answer without it."""
	if guest:
		return get_product_info_for_website(code, skip_quotation_creation=True)
	try:
		return get_product_info_for_website(code)
	except Exception:  # noqa: BLE001 - Webshop's cart refuses a user with no customer; price and stock hold
		return get_product_info_for_website(code, skip_quotation_creation=True)


@frappe.whitelist(allow_guest=True)
def part_offers(item_codes) -> dict:
	"""Price, stock and cart state of the parts of one callout, from Webshop's own `get_product_info_for_website`:
	`{"settings": {...Webshop Settings the panel follows}, "guest": bool, "parts": {code: offer}}`. Only parts with a
	published Website Item are answered. An offer has `price` (Webshop's formatted price, None when there is none or it
	is hidden), `mrp`, `uom`, `in_stock` (1, 0, or None when stock is not shown), `on_backorder`, `stock_qty`,
	`show_stock_qty` and `in_cart`."""
	asked = frappe.parse_json(item_codes or "[]")
	codes = [str(code) for code in dict.fromkeys(asked if isinstance(asked, list) else [])][:MAX_PARTS]
	guest = frappe.session.user == "Guest"
	answer = {"settings": {}, "guest": guest, "parts": {}}
	sold = _routes(codes)
	for code in (code for code in codes if code in sold):
		info = _product_info(code, guest)
		if not answer["settings"]:
			cart_settings = info.get("cart_settings") or {}
			answer["settings"] = {key: bool(cart_settings.get(key)) for key in CART_SETTINGS}
		answer["parts"][code] = _offer(info.get("product_info") or {})
	return answer

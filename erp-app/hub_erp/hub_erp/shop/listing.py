# License: MIT
"""The shop's product list, read for the whole page at once, as the Item Explorer reads its grid.

Webshop's listing call (`webshop/webshop/api.py` `get_product_filter_data`) builds a page with `ProductQuery`
(`webshop/webshop/product_data_engine/query.py`). Two of its steps grow with the shop, and on Spirit's shop (9,083
published parts) the first page took about 2.4 seconds:

- The count. `query_items` reads the name of every part the filters take, from the page's start to the end, and counts
  them in Python: 9,083 rows for the first page, about 1.7 of the 2.4 seconds.
- The parts. `add_display_details` works out each part of the page on its own: Webshop's `get_product_info_for_website`
  (the party and the price list, the price, the stock, the UOMs), then the "in stock" mark (the stock again), then the
  wishlist. About 13 queries for each part, of which the list uses the price and the mark.

`wrap` makes a subclass of `ProductQuery` that changes those two steps, and what a search term filters by (see below):

- The count is the database's: `count(*)` over Webshop's own query (the same filters, order and start), so it counts
  the same rows and sends one. The framework's list view counts the same way (`frappe/desk/reportview.py` `get_count`).
- The party and the price list are read once for the page, in Webshop's order, and each part gets the ERP's `get_price`
  with them, as `get_product_info_for_website` gives it. The price stays the ERP's, part by part: a Pricing Rule may be
  for one part, its group or its brand.
- The "in stock" mark is one query for the page for each Website Warehouse, over the Bins of the warehouse and, for a
  group, of every warehouse under it (as `group_stock.py` reads one part). A part on back order, or one that is not a
  stock item, is marked as Webshop marks it. The wishlist is one query.
- A search term filters by the parts the Item rule finds (`found_parts.py`), in place of Webshop's `like %term%` on four
  fields: one more row in `filters`, so the page, the count and the other filters are Webshop's own.

Webshop's source is not ours to edit, so hooks.py runs `install()` before every web request and every background job,
as for `group_stock.py`. It puts the subclass where Webshop's listing call makes its `ProductQuery`.
"""

import importlib
from collections import defaultdict
from typing import NamedTuple

import frappe
from frappe.query_builder.functions import Count  # pyright: ignore[reportAttributeAccessIssue]  Count comes from pypika by star import

from hub_erp.shop.found_parts import found_parts
from hub_erp.shop.group_stock import group_bounds

API_MODULE = "webshop.webshop.api"
PRODUCT_INFO_MODULE = "webshop.webshop.shopping_cart.product_info"
QUERY_MODULE = "webshop.webshop.product_data_engine.query"
WEBSITE_ITEM = "Website Item"
GUEST = "Guest"
_MARK = "_hub_erp_reads_the_page_at_once"
# Webshop's page length for every row (query.py, `query_items`), and its order.
EVERY_ROW = 184467440737095516
ORDER_BY = "ranking desc"

STOCK_UNDER_GROUP_SQL = """
	select bin.item_code, sum(bin.actual_qty)
	from `tabBin` bin
	join `tabWarehouse` warehouse on warehouse.name = bin.warehouse
	where bin.item_code in %(item_codes)s and warehouse.lft >= %(lft)s and warehouse.rgt <= %(rgt)s
	group by bin.item_code
"""
STOCK_IN_WAREHOUSE_SQL = """
	select bin.item_code, sum(bin.actual_qty)
	from `tabBin` bin
	where bin.item_code in %(item_codes)s and bin.warehouse = %(warehouse)s
	group by bin.item_code
"""


class PriceInputs(NamedTuple):
	price_list: str | None
	customer_group: str | None
	company: str | None
	party: object


def price_inputs() -> PriceInputs | None:
	"""What Webshop's `get_product_info_for_website` prices a part with, read in its order: the cart settings, the price
	list (which asks for the party), the party. None when it shows no price: the cart is off, prices are off, or they
	are hidden from a visitor who is not signed in."""
	info = importlib.import_module(PRODUCT_INFO_MODULE)
	settings = info.get_shopping_cart_settings()
	if not settings.enabled:
		return None
	price_list = info._set_price_list(settings, None)
	if not settings.show_price:
		return None
	party = info.get_party()
	if frappe.session.user == GUEST and settings.hide_price_for_guest:
		return None
	return PriceInputs(price_list, settings.default_customer_group, settings.company, party)


def in_stock_marks(items: list, codes: list[str]) -> dict:
	"""The "in stock" mark of each part, as Webshop's `ProductQuery.get_stock_availability` sets it: False on back order;
	for a part that is not a stock item, Webshop's own answer when it has a warehouse (a product bundle's parts) and True
	when it has none; for a stock item, whether the stock in its Website Warehouse is not 0, False with no warehouse."""
	stock_items = set(
		frappe.get_all("Item", filters={"name": ["in", codes], "is_stock_item": 1}, pluck="name")
	)
	query = importlib.import_module(QUERY_MODULE)
	marks, by_warehouse = {}, defaultdict(list)
	for item in items:
		warehouse = item.get("website_warehouse")
		if item.get("on_backorder"):
			marks[item.item_code] = False
		elif item.item_code not in stock_items:
			marks[item.item_code] = (
				query.get_non_stock_item_status(item.item_code, "website_warehouse") if warehouse else True
			)
		elif warehouse:
			by_warehouse[warehouse].append(item.item_code)
		else:
			marks[item.item_code] = False
	for warehouse, in_warehouse in by_warehouse.items():
		stocked = stocked_in(warehouse, in_warehouse)
		marks.update({code: code in stocked for code in in_warehouse})
	return marks


def stocked_in(warehouse: str, codes: list[str]) -> set[str]:
	"""The parts whose stock is not 0 in the warehouse and, for a group, in every warehouse under it. One query."""
	bounds = group_bounds(warehouse)
	if bounds:
		values = {"item_codes": tuple(codes), "lft": bounds[0], "rgt": bounds[1]}
		rows = frappe.db.sql(STOCK_UNDER_GROUP_SQL, values)
	else:
		rows = frappe.db.sql(STOCK_IN_WAREHOUSE_SQL, {"item_codes": tuple(codes), "warehouse": warehouse})
	return {code for code, qty in rows if float(qty or 0)}


def wished(codes: list[str]) -> set[str]:
	"""The parts on the user's wishlist. One query."""
	filters = {"parent": frappe.session.user, "item_code": ["in", codes]}
	return set(frappe.get_all("Wishlist Item", filters=filters, pluck="item_code"))


def wrap(product_query):
	"""Webshop's `ProductQuery`, with the count and the parts of a page read for the whole page."""

	class ShopProductQuery(product_query):
		def build_search_filters(self, search_term):
			self.filters.append(found_parts(search_term))

		def query_items(self, start=0):
			listing = {
				"filters": self.filters,
				"or_filters": self.or_filters,
				"limit_start": start,
				"order_by": ORDER_BY,
			}
			rows = frappe.db.get_all(WEBSITE_ITEM, limit_page_length=EVERY_ROW, run=False, **listing)
			count = frappe.qb.from_(rows).select(Count("*")).run()[0][0]
			page_length = EVERY_ROW if self.filter_with_discount else self.page_length
			items = frappe.db.get_all(
				WEBSITE_ITEM, fields=self.fields, limit_page_length=page_length, **listing
			)
			return items, count

		def add_display_details(self, result, discount_list, cart_items):
			if not result:
				return result, discount_list
			codes = [item.item_code for item in result]
			prices = price_inputs()
			show_stock = self.settings.show_stock_availability
			marks = in_stock_marks(result, codes) if show_stock else {}
			wishlist = wished(codes)
			info = importlib.import_module(PRODUCT_INFO_MODULE)
			for item in result:
				price = prices and info.get_price(
					item.item_code,
					prices.price_list,
					prices.customer_group,
					prices.company,
					party=prices.party,
				)
				if price:
					self.get_price_discount_info(item, price, discount_list)
				if show_stock:
					item.in_stock = marks[item.item_code]
				item.in_cart = item.item_code in cart_items
				item.wished = item.item_code in wishlist
			return result, discount_list

	setattr(ShopProductQuery, _MARK, True)
	return ShopProductQuery


def install() -> None:
	"""Puts the subclass where Webshop's listing call makes its `ProductQuery`. Safe to call again. Does nothing on a
	bench without Webshop."""
	try:
		api = importlib.import_module(API_MODULE)
	except ModuleNotFoundError:
		return
	if not getattr(api.ProductQuery, _MARK, False):
		api.ProductQuery = wrap(api.ProductQuery)

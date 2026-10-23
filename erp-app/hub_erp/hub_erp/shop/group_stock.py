# License: MIT
"""The shop's stock of a part in a group warehouse, read in one query.

Webshop shows a part's stock from its Website Item's `website_warehouse`. For a group warehouse it reads every
warehouse under the group with one query each, and the product list does it twice for each part: once for the price
and stock (`webshop/webshop/utils/product.py` `get_web_item_qty_in_stock`) and once for the "in stock" mark
(`webshop/templates/pages/wishlist.py` `get_stock_availability`, which `ProductQuery.get_stock_availability` calls).
A shop whose warehouse is a group of 2,039 bin locations ran about 4,080 queries for each part, and the first page of
24 parts ran past the 120-second time-out.

`install()` wraps both functions. For a group warehouse each reads the Bins of every warehouse under the group (the
`lft`/`rgt` of the warehouse tree, the group itself included, as ERPNext's `get_child_warehouses`) in one query.
Everything else is as Webshop has it: the sales UOM's conversion factor, the expired batches taken off each warehouse
(Webshop's own `adjust_qty_for_expired_items`), and the answer. A warehouse that is not a group, or no warehouse, goes
to Webshop's own function. Webshop's source is not ours to edit, so hooks.py runs `install()` before every web request
and every background job, as for `supplier_pi/no_price_insert.py`.
"""

import functools
import importlib

import frappe
from frappe.utils import flt

WAREHOUSE = "Warehouse"
_MARK = "_hub_erp_reads_group_stock_once"
# The modules that hold Webshop's stock function under its own name (each imports it by name).
QTY_MODULES = (
	"webshop.webshop.utils.product",
	"webshop.webshop.shopping_cart.product_info",
	"webshop.webshop.shopping_cart.cart",
)
AVAILABILITY_MODULE = "webshop.templates.pages.wishlist"

# Webshop's query (utils/product.py), for every warehouse under the group at once.
QTY_SQL = """
	select bin.warehouse, bin.actual_qty / coalesce(uom.conversion_factor, 1)
	from `tabBin` bin
	join `tabWarehouse` warehouse on warehouse.name = bin.warehouse
	join `tabItem` item on bin.item_code = item.item_code
	left join `tabUOM Conversion Detail` uom on item.sales_uom = uom.uom and uom.parent = item.item_code
	where bin.item_code = %(item_code)s and warehouse.lft >= %(lft)s and warehouse.rgt <= %(rgt)s
"""
AVAILABILITY_SQL = """
	select sum(bin.actual_qty)
	from `tabBin` bin
	join `tabWarehouse` warehouse on warehouse.name = bin.warehouse
	where bin.item_code = %(item_code)s and warehouse.lft >= %(lft)s and warehouse.rgt <= %(rgt)s
"""


def group_bounds(warehouse: str | None) -> tuple | None:
	"""The `lft` and `rgt` of a group warehouse, or None for a warehouse that is not a group, or no warehouse."""
	if not warehouse or frappe.get_cached_value(WAREHOUSE, warehouse, "is_group") != 1:
		return None
	return tuple(frappe.get_cached_value(WAREHOUSE, warehouse, ["lft", "rgt"]))


def website_warehouse(item_code: str, field: str, template: str | None) -> str | None:
	"""The warehouse Webshop reads for a part: its Website Item's, else its template's."""
	warehouse = frappe.db.get_value("Website Item", {"item_code": item_code}, field)
	if not warehouse and template and template != item_code:
		warehouse = frappe.db.get_value("Website Item", {"item_code": template}, field)
	return warehouse


def qty_in_group(item_code: str, bounds: tuple, adjust_for_expired) -> float:
	"""The stock of a part in every warehouse under a group, as Webshop counts it warehouse by warehouse: the first row
	of each, with the expired batches taken off by Webshop's `adjust_for_expired`."""
	lft, rgt = bounds
	rows = frappe.db.sql(QTY_SQL, {"item_code": item_code, "lft": lft, "rgt": rgt})
	first_row = {}
	for warehouse, qty in rows:
		first_row.setdefault(warehouse, qty)
	if not first_row:
		return 0.0
	if not _has_expired_batches(item_code):
		return float(sum(flt(qty) for qty in first_row.values()))
	return float(
		sum(adjust_for_expired(item_code, [(qty,)], warehouse) for warehouse, qty in first_row.items())
	)


def _has_expired_batches(item_code: str) -> bool:
	from webshop.webshop.utils.product import get_expired_batches

	batches = frappe.get_all("Batch", filters=[{"item": item_code}], fields=["expiry_date", "name"])
	return bool(get_expired_batches(batches))


def wrap_qty(original, adjust_for_expired):
	"""Webshop's `get_web_item_qty_in_stock`, with a group warehouse read in one query."""

	@functools.wraps(original)
	def get_web_item_qty_in_stock(item_code, item_warehouse_field, warehouse=None):
		template, is_stock_item = frappe.db.get_value("Item", item_code, ["variant_of", "is_stock_item"])
		warehouse = warehouse or website_warehouse(item_code, item_warehouse_field, template)
		bounds = group_bounds(warehouse)
		if not bounds:
			return original(item_code, item_warehouse_field, warehouse)
		total = qty_in_group(item_code, bounds, adjust_for_expired)
		return frappe._dict(
			{"in_stock": (total > 0 and 1) or 0, "stock_qty": total, "is_stock_item": is_stock_item}
		)

	setattr(get_web_item_qty_in_stock, _MARK, True)
	return get_web_item_qty_in_stock


def wrap_availability(original):
	"""Webshop's `get_stock_availability`, with a group warehouse read in one query."""

	@functools.wraps(original)
	def get_stock_availability(item_code, warehouse):
		bounds = group_bounds(warehouse)
		if not bounds:
			return original(item_code, warehouse)
		lft, rgt = bounds
		rows = frappe.db.sql(AVAILABILITY_SQL, {"item_code": item_code, "lft": lft, "rgt": rgt})
		return bool(flt(rows[0][0] if rows else 0))

	setattr(get_stock_availability, _MARK, True)
	return get_stock_availability


def install() -> None:
	"""Wraps Webshop's two stock functions where Webshop calls them. Safe to call again. Does nothing on a bench
	without Webshop."""
	try:
		holders = [importlib.import_module(name) for name in QTY_MODULES]
		wishlist = importlib.import_module(AVAILABILITY_MODULE)
	except ModuleNotFoundError:
		return
	product = holders[0]
	original = product.get_web_item_qty_in_stock
	if not getattr(original, _MARK, False):
		wrapped = wrap_qty(original, product.adjust_qty_for_expired_items)
		for module in holders:
			if getattr(module, "get_web_item_qty_in_stock", None) is original:
				module.get_web_item_qty_in_stock = wrapped
	if not getattr(wishlist.get_stock_availability, _MARK, False):
		wishlist.get_stock_availability = wrap_availability(wishlist.get_stock_availability)

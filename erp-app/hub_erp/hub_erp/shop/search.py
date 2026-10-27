# License: MIT
"""Shop search that puts the part with exactly the typed code first.

Webshop finds a part by `like %term%` on its code, name and long description and lists the hits by their
Website Item ranking (webshop/webshop/product_data_engine/query.py:200-221, `build_search_filters`). Someone who
types a part code, such as 12345, gets every part whose code or text holds those digits, in ranking order, and
the part itself may not be on the first page. These two calls stand in for Webshop's (`override_whitelisted_methods`
in hooks.py), run it, and then put the published part whose code is the typed text first:

- `get_product_filter_data`: the listing page's search (webshop/webshop/api.py:12). The part is moved to the
  front of the page that holds it. On the first page of a plain search (no category, field or attribute filter)
  that does not hold it, the part is added at the front and every hit stays, so the page may hold one more part
  than its length. A later page of a plain search drops the part, since the first page shows it. When a company app
  names a finished good filter, it also turns the finished goods a visitor picked into a filter (`finished_good_filter.scope`) and adds
  `total_count`, the parts the whole search has, which the page shows as "1-24 of N parts".
- `search`: the search box's drop-down (webshop/templates/pages/product_search.py:67), the same way.

The match is the database's: a code compared with `=`, so it ignores case like the rest of the shop. A part
that is not published, or that Webshop hides (variants, when Hide Variants is on), is not added.
"""

import json
from collections.abc import Sequence

import frappe
from webshop.templates.pages.product_search import search as webshop_search
from webshop.webshop.api import get_product_filter_data as webshop_get_product_filter_data
from webshop.webshop.product_data_engine.query import ProductQuery

from hub_erp.shop import finished_good_filter

WEBSITE_ITEM = "Website Item"
# The columns of a drop-down row (product_search.py:41-45).
DROPDOWN_FIELDS = [
	"web_item_name",
	"item_name",
	"item_code",
	"brand",
	"route",
	"website_image",
	"thumbnail",
	"item_group",
	"description",
	"web_long_description as website_description",
	"website_warehouse",
	"ranking",
]


def put_exact_first(rows: Sequence, term: str | None) -> list:
	"""The rows with those whose `item_code` is the term (ignoring case) first, the others in their order."""
	term = (term or "").strip().casefold()
	if not term:
		return list(rows)
	return sorted(rows, key=lambda row: (row.get("item_code") or "").casefold() != term)


@frappe.whitelist(allow_guest=True)
def get_product_filter_data(query_args=None):
	"""Stands in for Webshop's listing call. Returns what it returns, with the exact part first. With a finished good filter
	(finished_good_filter.py), the picked finished goods are a filter too, and `total_count` is the parts the whole search has."""
	args = finished_good_filter.scope(
		json.loads(query_args) if isinstance(query_args, str) else (query_args or {})
	)
	result = webshop_get_product_filter_data(args)
	if not isinstance(result, dict) or result.get("exc"):
		return result
	start = 0 if args.get("from_filters") else _as_int(args.get("start"))
	term = (args.get("search") or "").strip()
	if term:
		items = put_exact_first(result.get("items") or [], term)
		if _is_plain(args):
			if start:
				items = [item for item in items if not _has_exact([item], term)]
			elif not _has_exact(items, term):
				part = _listing_row(term)
				if part:
					items = [part, *items]
		result = {**result, "items": items}
	if finished_good_filter.finished_good_setup():
		result = {
			**result,
			"total_count": max(
				(result.get("items_count") or 0) + start, start + len(result.get("items") or [])
			),
		}
	return result


@frappe.whitelist(allow_guest=True)
def search(query):
	"""Stands in for Webshop's search box call. Returns what it returns, with the exact part first."""
	result = webshop_search(query)
	term = (query or "").strip()
	rows = put_exact_first(result.get("product_results") or [], term)
	if term and not _has_exact(rows, term):
		code = _published_code(term)
		if code:
			part = frappe.db.get_all(
				WEBSITE_ITEM, filters={"item_code": code, "published": 1}, fields=DROPDOWN_FIELDS, limit=1
			)
			rows = [*part, *rows][:10]
	return {**result, "product_results": rows}


def _has_exact(rows: Sequence, term: str) -> bool:
	return any((row.get("item_code") or "").casefold() == term.casefold() for row in rows)


def _is_plain(args: dict) -> bool:
	return not (
		args.get("item_group")
		or any((args.get("field_filters") or {}).values())
		or any((args.get("attribute_filters") or {}).values())
	)


def _as_int(value) -> int:
	try:
		return int(value or 0)
	except TypeError, ValueError:
		return 1


def _published_code(term: str) -> str | None:
	return frappe.db.get_value(WEBSITE_ITEM, {"item_code": term, "published": 1}, "item_code")


def _listing_row(term: str):
	"""The listing row of the published part with this code, built by Webshop's own query (price, stock, cart)
	so it looks like the rest. None when there is no such part, or Webshop's filters hide it."""
	code = _published_code(term)
	if not code:
		return None
	query = ProductQuery()
	query.filters.append(["item_code", "=", code])
	items = query.query({}, {}, None, 0, None)["items"]
	return items[0] if items else None

# License: MIT
"""Shop search: the parts the Item rule finds, with the part whose code is exactly the typed text first.

Webshop finds a part by `like %term%` on its code, name and long description, which reads the whole table
(webshop/webshop/product_data_engine/query.py:200-221, `build_search_filters`). These two calls stand in for
Webshop's (`override_whitelisted_methods` in hooks.py). They find the parts through the Item rule's index (ERPNext's
Item Search Index, docs/search.md), the code or the name anywhere, the middle of a word too, and nothing else: a text
the index does not answer (shorter than three characters, or before the index is built) finds no part. Webshop then
lists those parts, by their Website Item ranking, with its own filters, prices and stock. Someone who types a part
code, such as 12345, gets every part whose code or name holds those digits, and the part itself may not be on the
first page, so the published part whose code is the typed text is put first:

- `get_product_filter_data`: the listing page's search (webshop/webshop/api.py:12). The part is moved to the
  front of the page that holds it. On the first page of a plain search (no category, field or attribute filter)
  that does not hold it, the part is added at the front and every hit stays, so the page may hold one more part
  than its length. A later page of a plain search drops the part, since the first page shows it. When a company app
  names a finished good filter, it also turns the finished goods a visitor picked into a filter (`finished_good_filter.scope`) and adds
  `total_count`, the parts the whole search has, which the page shows as "1-24 of N parts".
- `search`: the search box's drop-down (webshop/templates/pages/product_search.py:67): the first ten published parts
  the index finds, by ranking, and Webshop's own category suggestions.

The match is the database's: a code compared with `=`, so it ignores case like the rest of the shop. A part
that is not published, or that Webshop hides (variants, when Hide Variants is on), is not added.
"""

import json
from collections.abc import Sequence

import frappe
from webshop.templates.pages.product_search import get_category_suggestions
from webshop.templates.pages.product_search import search as webshop_search
from webshop.webshop.api import get_product_filter_data as webshop_get_product_filter_data
from webshop.webshop.product_data_engine.query import ProductQuery

from hub_erp.search import engine
from hub_erp.shop import finished_good_filter

ITEM = "Item"
WEBSITE_ITEM = "Website Item"
# The Item fields the shop's text is found in.
SEARCHED_FIELDS = ["name", "item_name"]
# The most parts the drop-down shows, as Webshop's own.
DROPDOWN_LIMIT = 10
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
	term = (args.get("search") or "").strip()
	found = _found(term)
	result = webshop_get_product_filter_data(_of_parts(args, found) if term else args)
	if not isinstance(result, dict) or result.get("exc"):
		return result

	start = 0 if args.get("from_filters") else _as_int(args.get("start"))
	if term:
		items = put_exact_first(result.get("items") or [], term)
		if _is_plain(args):
			if start:
				items = [item for item in items if not _has_exact([item], term)]
			elif found and not _has_exact(items, term):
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
	"""Stands in for Webshop's search box call: the published parts the Item rule finds, with the exact part first, and
	Webshop's category suggestions. An empty box is Webshop's own."""
	term = (query or "").strip()
	if not term:
		return webshop_search(query)

	found = _found(term)
	rows = []
	if found:
		rows = frappe.get_all(
			WEBSITE_ITEM,
			filters=[[WEBSITE_ITEM, "item_code", "in", found], [WEBSITE_ITEM, "published", "=", 1]],
			fields=DROPDOWN_FIELDS,
			order_by="ranking desc",
			limit=DROPDOWN_LIMIT,
		)
	rows = put_exact_first(rows, term)
	if found and not _has_exact(rows, term):
		code = _published_code(term)
		if code:
			part = frappe.db.get_all(
				WEBSITE_ITEM, filters={"item_code": code, "published": 1}, fields=DROPDOWN_FIELDS, limit=1
			)
			rows = [*part, *rows][:DROPDOWN_LIMIT]

	return {"product_results": rows, "category_results": get_category_suggestions(term).get("results") or []}


def _found(term: str) -> list[str]:
	"""The Items the Item rule's index finds for the shop's text: none for no text, or when the index does not answer."""
	return engine.index_names(ITEM, term, SEARCHED_FIELDS) if term else []


def _of_parts(args: dict, found: list[str]) -> dict:
	"""Webshop's listing arguments for the parts found, in place of its own search, kept to the parts an `item_code` filter
	already holds (the finished goods picked). No Item has a blank code, so a text the index finds nothing for lists
	nothing."""
	field_filters = dict(args.get("field_filters") or {})
	scoped = set(field_filters.get("item_code") or [])
	if scoped:
		found = [code for code in found if code in scoped]

	return {**args, "search": None, "field_filters": {**field_filters, "item_code": found or [""]}}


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

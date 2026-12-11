# License: MIT
"""The parts the shop's search finds: the Website Items whose Item the Item rule finds by the typed text (docs/erp-app/search/items.md)."""

import frappe

from hub_erp.search import engine
from hub_erp.search.rules import rule_of

ITEM = "Item"
WEBSITE_ITEM = "Website Item"
# The Item fields the shop's text is found in.
SEARCHED_FIELDS = ["name", "item_name"]


def found_parts(term: str):
	"""The condition on a Website Item that its Item is one the Item rule finds for `term` in its code or name: the Item
	Search Index's Items, or the Item table's when the index cannot answer. It is a condition for a read of Website Item
	(`filters`), so the database applies it with that read's own filters, order and page; it is not a list of codes. A text
	shorter than the rule's fewest characters finds no part."""
	names = engine.index_names_query(ITEM, term, SEARCHED_FIELDS)

	return frappe.qb.DocType(WEBSITE_ITEM)["item_code"].isin(names)


def can_find(term: str) -> bool:
	"""Whether `term` is long enough for the Item rule to find a part by it (its fewest characters)."""
	return len(term) >= rule_of(ITEM).min_chars

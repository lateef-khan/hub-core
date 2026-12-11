# License: MIT
"""The search engine for Hub Core's own screens: pickers, lists and explorers (docs/erp-app/search/who-asks.md).

`find` answers with the same rule as the Link boxes (`link_query`), as dicts, with the caller's own rights. A screen sends its
scope as filters.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr

from hub_erp.search import engine
from hub_erp.search.rules import rule_of

# The most rows one call gives.
PAGE_MAX = 500


@frappe.whitelist()
def find(
	doctype: str, txt: str | None = None, filters=None, start: int = 0, page_len: int | None = None
) -> list[dict]:
	"""The page of the documents of `doctype` that `txt` finds by its rule, as `{name, ...}` with the title field and the search
	fields. Text shorter than the rule's `min_chars` finds nothing. A DocType with no rule is refused."""
	rule = rule_of(doctype)
	if rule is None:
		frappe.throw(_("This search finds only a DocType that has a search rule."), frappe.PermissionError)

	text = cstr(txt).strip()
	if len(text) < rule.min_chars:
		return []

	if isinstance(filters, str):
		filters = frappe.parse_json(filters)
	length = min(cint(page_len) or rule.page_len, PAGE_MAX)
	fields = engine.shown_fields(frappe.get_meta(doctype))

	return engine.find(doctype, text, filters, max(cint(start), 0), length, fields, rule=rule)

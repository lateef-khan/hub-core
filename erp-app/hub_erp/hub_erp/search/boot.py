# License: MIT
"""The search facts a Desk search box needs, in the Desk's boot (`extend_bootinfo` in hooks.py), so the box waits for as many
characters as the server asks with (`public/js/search/search_box.js`) and a list knows whether it shows the one search box
(`public/js/search/list_search.js`). Each number has one home: a rule, or `list_search.py`."""

from hub_erp.search import list_search
from hub_erp.search.rules import rules


def extend_boot(bootinfo) -> None:
	"""Adds `hub_erp_search`: `{"min_chars": {doctype: fewest characters}, "lists": [...], "list_min_chars": n}`."""
	bootinfo["hub_erp_search"] = {
		"min_chars": {doctype: rule.min_chars for doctype, rule in rules().items()},
		"lists": list_search.lists_with_box(),
		"list_min_chars": list_search.MIN_CHARS,
	}

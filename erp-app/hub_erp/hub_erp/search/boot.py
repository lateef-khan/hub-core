# License: MIT
"""The fewest characters of each search rule, in the Desk's boot (`extend_bootinfo` in hooks.py), so a search box waits for as
many as the server asks with (`public/js/search/search_box.js`). One place holds the number: the rule."""

from hub_erp.search.rules import rules


def extend_boot(bootinfo) -> None:
	"""Adds `hub_erp_search`: `{"min_chars": {doctype: fewest characters}}`."""
	bootinfo["hub_erp_search"] = {"min_chars": {doctype: rule.min_chars for doctype, rule in rules().items()}}

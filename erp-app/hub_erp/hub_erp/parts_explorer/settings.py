# License: MIT
"""The Parts Explorer's site setting: the most rows one call sends.

It lives in the Parts Explorer Settings Single. Each user's own page size is a user setting that the page stores;
a call never sends more rows than this limit, whatever the user asked for.
"""

import frappe

SETTINGS = "Parts Explorer Settings"
# What the DocType's field holds until someone saves another value.
DEFAULT_MAX_ROWS = 2000


def max_rows_per_call() -> int:
	"""The site's limit on the rows of one call."""
	value = int(frappe.db.get_single_value(SETTINGS, "max_rows_per_call") or 0)
	return value if value > 0 else DEFAULT_MAX_ROWS


def page_length(requested: int | str | None) -> int:
	"""The rows to send: what the user asked for, between 1 and the site's limit. No request means the limit."""
	limit = max_rows_per_call()
	if requested in (None, ""):
		return limit
	return min(max(1, int(requested)), limit)

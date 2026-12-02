# License: MIT
"""What the database says: a Country's ISO code, and a country's rows of the Code List (`load.py`)."""

import frappe

from hub_erp.shared.like import like_prefix
from hub_erp.state_list.load import CODE_LIST
from hub_erp.state_list.states import Row, prefix, resolve


def country_code(country: str | None) -> str:
	"""The ISO alpha-2 code of the Country (the framework keeps it in lower case, `us`), upper case; blank when there is none."""
	if not country:
		return ""

	return (frappe.db.get_value("Country", country, "code", cache=True) or "").upper()


def rows_for(code: str) -> list[Row]:
	"""The `(ISO code, name)` of every state or province of the country with the ISO alpha-2 `code`."""
	rows = frappe.get_all(
		"Common Code",
		filters={"code_list": CODE_LIST, "common_code": ["like", like_prefix(prefix(code))]},
		fields=["common_code", "title"],
		as_list=True,
	)

	return [(common_code, title) for common_code, title in rows]


def state_code(country_code: str, typed: str) -> str | None:
	"""The code to store for the state or province `typed` (a name, a code or a full ISO code) of the country with the ISO
	alpha-2 `country_code`; blank for a blank `typed`; None when the country's list has no one row for it. Every place that
	turns a typed state into its code (the save check, the address suggestions, the tax request) calls this."""
	return resolve(typed, country_code, rows_for(country_code))

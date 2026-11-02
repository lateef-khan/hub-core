# License: MIT
"""Warranty terms: what an Item's warranty gives each component of a unit, for each use.

A company lists its **Warranty Components** (a frame, a motor, a battery...) and its **Warranty Uses** (home or business
use...). An Item's **Warranty Terms** table (`warranty_terms`, an Item Warranty Term per row) gives a component days or a
lifetime, for one use or for any. An Item with no terms gives ERPNext's own `warranty_period` to the whole unit. The rule
is `rule.terms_of`; these read what it needs.

- `terms_of(item_code, use)`: the Item's terms for a use.
- `uses_of(item_code)`: the uses its terms name. The Register dialog asks for one when there are two or more.
- `use_types(uses)`: the Customer Type each use is for, so a coverage made with no use takes the buyer's.
- `check_terms`: the Item's `validate` hook. A component has one row for each use.
"""

import frappe
from frappe import _

from hub_erp.service import rule
from hub_erp.service.types.term import Term

ITEM = "Item"
TERM = "Item Warranty Term"
TERMS_FIELD = "warranty_terms"
WARRANTY_COMPONENT = "Warranty Component"
WARRANTY_USE = "Warranty Use"


def term_rows(item_code: str) -> list:
	"""The rows of the Item's Warranty Terms, in the order of its table."""
	return frappe.get_all(
		TERM,
		filters={"parenttype": ITEM, "parentfield": TERMS_FIELD, "parent": item_code},
		fields=rule.TERM_FIELDS,
		order_by="idx asc",
	)


def terms_of(item_code: str, use: str | None = None) -> list[Term]:
	"""What the Item's warranty gives each component for `use` (`rule.terms_of`). Empty: it gives no warranty."""
	item = frappe.get_cached_value(ITEM, item_code, rule.ITEM_FIELDS, as_dict=True) or {}
	return rule.terms_of(item, term_rows(item_code), use)


def uses_of(item_code: str) -> list[str]:
	"""The uses the Item's terms name, in the order of its table."""
	return rule.uses_of(term_rows(item_code))


def use_types(uses: list[str]) -> dict[str, str]:
	"""The Customer Type each of the uses is for (its `customer_type`), for the uses that name one."""
	return dict(
		frappe.get_all(
			WARRANTY_USE,
			filters={"name": ("in", uses), "customer_type": ("is", "set")},
			fields=["name", "customer_type"],
			as_list=True,
		)
	)


def check_terms(doc, method=None) -> None:
	"""The `validate` hook of Item: each component has one row for each use (and one for any use), and a lifetime row
	has no days."""
	seen = set()
	for row in doc.get(TERMS_FIELD) or []:
		key = (row.component, row.use or None)
		if key in seen:
			frappe.throw(
				_("Row {0} of Warranty Terms: {1} has a row for {2} already.").format(
					row.idx, row.component, row.use or _("any use")
				)
			)
		seen.add(key)
		if row.lifetime:
			row.days = 0

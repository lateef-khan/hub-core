# License: MIT
"""Keeps a state or province to the list (`load.py`) on every save, whoever saves: the Desk, the shop, an import, a feed, the AI.

Each DocType of the one list of state boxes (`fields.py`, the `hub_erp_state_fields` hook) has this `validate` hook. On save,
a state that changed (or whose country changed) is changed to the stored code when it names exactly one row of its country's
list (`Texas`, `US-TX`, `tx` all become `TX`), and the save is refused when it names none. A state with no country cannot be judged and is refused too. A state that did not change
is left alone, so an old record with a free-text state still saves, and the clean-up of old data is a separate script.

A country with no ISO code in the framework's Country list cannot be judged either; its state is kept as typed.
"""

import frappe
from frappe import _

from hub_erp.state_list import lookup
from hub_erp.state_list.fields import SITE_COUNTRY, state_fields


def check_states(doc, method=None) -> None:
	"""The `validate` hook of each DocType of the list. A row whose country is the site's (a Warehouse has no country
	field) takes the country of System Settings."""
	for state_field, country_field in state_fields().get(doc.doctype, {}).items():
		check_state(doc, state_field, None if country_field == SITE_COUNTRY else country_field)


def check_state(doc, state_field: str, country_field: str | None) -> None:
	typed = (doc.get(state_field) or "").strip()
	if not typed or not changed(doc, state_field, country_field):
		return

	label = doc.meta.get_label(state_field)
	country = (
		doc.get(country_field) if country_field else frappe.db.get_single_value("System Settings", "country")
	)
	if not country:
		frappe.throw(_("{0}: choose the country before the state or province.").format(frappe.bold(_(label))))

	code = lookup.country_code(country)
	if not code:
		return

	found = lookup.state_code(code, typed)
	if found is None:
		frappe.throw(
			_("{0}: {1} is not a state or province of {2}. Choose one from the list.").format(
				frappe.bold(_(label)), frappe.bold(typed), country
			)
		)

	doc.set(state_field, found)


def changed(doc, state_field: str, country_field: str | None) -> bool:
	return doc.has_value_changed(state_field) or bool(country_field and doc.has_value_changed(country_field))

# License: MIT
"""Hub Core runs the "Offer in Turn" rules itself; Frappe skips them (`offer_rule.py`).

- `on_update`, on every save of every record (`hooks.py` `doc_events` "*"): when the record's DocType has an enabled offer
  rule, the code of each party type those rules offer to starts its offers. It runs whatever ToDos the record has.
- `expire_offers`, each hour (`hooks.py` `scheduler_events`): each party type's code expires its open offers past their
  reply time and moves their records on.

The code of a party type (`PARTIES`) is a module with `DOCTYPES` (the records it can be offered), `PARTY_FIELD` (the field
of the record an Accept writes the party in), `STEPS` (the ranking steps of a new rule), `validate_rule(rule)`,
`start(doc)` and `expire_offers()`. Book visit, a Decline and the staff buttons call that code directly.
"""

import frappe
from frappe.cache_manager import get_doctype_map
from frappe.model import log_types

from hub_erp.service.offer_rules.names import OFFER_IN_TURN, RULE, SUPPLIER

PARTIES = {SUPPLIER: "hub_erp.service.contractors.offers"}


def party(party_type: str | None):
	"""The code of a party type, or None for one the app cannot offer to."""
	path = PARTIES.get(party_type or "")
	return frappe.get_module(path) if path else None


def offer_rules_key(doctype: str) -> str:
	return f"offer_rules_for_{doctype}"


def offer_rules(doctype: str) -> list[str]:
	"""The enabled offer rules of the DocType. Cached as Frappe caches its rules; a rule's save clears it."""
	rows = get_doctype_map(
		RULE,
		offer_rules_key(doctype),
		filters={"document_type": doctype, "disabled": 0, "rule": OFFER_IN_TURN},
	)
	return [row.get("name") for row in rows]


def on_update(doc, method=None) -> None:
	if (
		frappe.flags.in_install
		or frappe.flags.in_patch
		or frappe.flags.in_migrate
		or doc.doctype in log_types
	):
		return

	names = offer_rules(doc.doctype)
	if not names:
		return

	party_types = frappe.get_all(
		RULE, filters={"name": ("in", names)}, pluck="offer_party_type", distinct=True
	)
	for party_type in sorted(filter(None, party_types)):
		code = party(party_type)
		if code and doc.doctype in code.DOCTYPES:
			code.start(doc)


def expire_offers() -> None:
	for path in PARTIES.values():
		frappe.get_module(path).expire_offers()

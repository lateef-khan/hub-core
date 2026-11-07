# License: MIT
"""What an "Offer in Turn" rule changes in Frappe's Assignment Rule class (`hooks.py` `extend_doctype_class`).

Frappe runs every enabled Assignment Rule of a record's DocType on each save (`assignment_rule.apply`). That function
would stop an offer rule at the record's first ToDo, run it only on a save, and close or open again every ToDo of the
record, a technician's too. It skips a rule whose `is_rule_not_applicable_today()` is True in each of its steps, so an
offer rule says True here, always, and Hub Core runs offer rules itself (`runner.py`). Frappe's own rules are left as
Frappe made them.

The live test `__tests__/test_live_offer_rule.py` runs Frappe's real `apply` with an offer rule on, so a Frappe update
that renames these methods fails it instead of breaking offers with no error.
"""

import frappe
from frappe import _
from frappe.cache_manager import clear_doctype_map

from hub_erp.service.offer_rules import conditions, runner
from hub_erp.service.offer_rules.names import NEXT_IN_TURN, OFFER_IN_TURN, RULE

# Frappe's form requires these of its own rule types. Its server does not check `mandatory_depends_on`, which
# `rule_type.py` uses so an offer rule may leave them blank, so this checks them for Frappe's rule types.
FRAPPE_REQUIRED = ("assign_condition", "assignment_days")


class OfferInTurn:
	def validate(self):
		super().validate()
		if self.rule == OFFER_IN_TURN:
			self.validate_offer_rule()
		else:
			self.require_frappe_fields()

	def clear_cache(self):
		super().clear_cache()
		clear_doctype_map(self.doctype, runner.offer_rules_key(self.document_type))

	def is_rule_not_applicable_today(self):
		if self.rule == OFFER_IN_TURN:
			return True
		return super().is_rule_not_applicable_today()

	def safe_eval(self, fieldname, doc):
		if self.rule != OFFER_IN_TURN:
			return super().safe_eval(fieldname, doc)
		return conditions.holds(self.get(fieldname), doc, self.name, blank=fieldname == "assign_condition")

	def require_frappe_fields(self):
		for fieldname in FRAPPE_REQUIRED:
			if not self.get(fieldname):
				label = self.meta.get_label(fieldname)
				frappe.throw(
					_("Value missing for {0}: {1}").format(_(self.doctype), _(label)), frappe.MandatoryError
				)

	def validate_offer_rule(self):
		party = runner.party(self.offer_party_type)
		if not party:
			frappe.throw(_("The app cannot offer to {0}.").format(self.offer_party_type or _("no one")))
		if self.document_type not in party.DOCTYPES:
			frappe.throw(
				_("An offer to a {0} is for {1} only.").format(
					_(self.offer_party_type), ", ".join(_(doctype) for doctype in party.DOCTYPES)
				)
			)

		self.offer_party_field = party.PARTY_FIELD
		self.offer_after_limit = self.offer_after_limit or NEXT_IN_TURN
		if self.is_new() and not self.offer_steps:
			for step in party.STEPS:
				self.append("offer_steps", {"step": step})

		steps = [row.step for row in self.offer_steps]
		repeated = sorted({step for step in steps if steps.count(step) > 1})
		if repeated:
			frappe.throw(_("Each ranking step may be there once: {0}.").format(", ".join(repeated)))
		if self.offer_by_itself and self.offer_reply_days <= 0:
			frappe.throw(_("Days to Reply must be more than 0."))
		if self.offer_by_itself and self.offer_max_offers < 1:
			frappe.throw(_("Most Offers must be 1 or more."))

		self.validate_person_rule()
		party.validate_rule(self)

	def validate_person_rule(self):
		if not self.offer_person_rule:
			return

		values = frappe.db.get_value(RULE, self.offer_person_rule, ["rule", "document_type"], as_dict=True)
		if (
			self.offer_person_rule == self.name
			or not values
			or values.rule == OFFER_IN_TURN
			or values.document_type != self.document_type
		):
			frappe.throw(
				_(
					"Then a Person must be an Assignment Rule on {0} that gives the record to a person."
				).format(_(self.document_type))
			)

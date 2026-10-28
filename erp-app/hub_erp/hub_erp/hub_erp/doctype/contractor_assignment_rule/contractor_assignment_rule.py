# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document


class ContractorAssignmentRule(Document):
	"""Which contractor a job (a visit) goes to, by fixed ranking steps with settings, and whether the job is offered
	by itself, one contractor at a time (`service/contractors`).

	It has the shape of Frappe's Assignment Rule: what it applies to, its conditions, a priority and an on/off switch.
	The conditions are fields, not code."""

	def validate(self):
		if self.auto_assign and self.reply_days <= 0:
			frappe.throw(_("Days to Reply must be more than 0."))
		if self.auto_assign and self.max_offers < 1:
			frappe.throw(_("Most Offers must be 1 or more."))
		if self.auto_assign and not (self.offer_preferred or self.offer_others):
			frappe.throw(
				_("Offer the job to a dealer's preferred contractor, to the other contractors, or to both.")
			)

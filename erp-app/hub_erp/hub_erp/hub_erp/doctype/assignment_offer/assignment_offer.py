# License: MIT

import frappe
from frappe.model.document import Document


class AssignmentOffer(Document):
	"""One record offered to one party, with the time to reply: Offered, then Accepted, Declined, Expired, or Withdrawn
	when a person books the record another way (`service/offer_rules`, and for a contractor `service/contractors/offers.py`).

	Only the code makes and changes an offer. The record and the party are references, so an "Offer in Turn" Assignment
	Rule can offer any DocType to any party type it knows."""

	def before_insert(self):
		# A Dynamic Link cannot fetch, so the party's email is read here, for the Notification that emails the offer.
		if self.party_type and self.party and not self.party_email:
			fieldname = "email_id" if frappe.get_meta(self.party_type).has_field("email_id") else "email"
			self.party_email = frappe.db.get_value(self.party_type, self.party, fieldname)

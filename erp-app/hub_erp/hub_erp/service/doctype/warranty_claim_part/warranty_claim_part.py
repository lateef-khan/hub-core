# License: MIT

from frappe.model.document import Document


class WarrantyClaimPart(Document):
	"""One part line of a Warranty Claim: a part to add to the unit, or the faulty part to take out.

	The claim's own code reads the rows (`hub_erp.service.claims`); a row has no rule of its own."""

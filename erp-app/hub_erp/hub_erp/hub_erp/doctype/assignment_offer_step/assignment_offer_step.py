# License: MIT

from frappe.model.document import Document


class AssignmentOfferStep(Document):
	"""One ranking step of an "Offer in Turn" Assignment Rule (`service/offer_rules`). The rows rank in their order.

	The contractors code reads the rows (`service/contractors/rules.py`); a row has no rule of its own."""

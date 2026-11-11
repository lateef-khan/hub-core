# License: MIT

from frappe.model.document import Document


class PartnerRequestLine(Document):
	"""One Sales Order line of a Partner Request, with what was left to ship on it when it was sent."""

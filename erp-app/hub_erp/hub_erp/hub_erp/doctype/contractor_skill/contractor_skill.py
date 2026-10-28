# License: MIT

from frappe.model.document import Document


class ContractorSkill(Document):
	"""One skill a contractor has: a row of the Supplier's "Skills" (`service/contractors`).

	The ranking reads the rows; a row has no rule of its own."""

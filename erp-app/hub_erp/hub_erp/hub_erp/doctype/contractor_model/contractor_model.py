# License: MIT

from frappe.model.document import Document


class ContractorModel(Document):
	"""One model a contractor is certified to repair: a row of the Supplier's "Certified models" (`service/contractors`).

	The contractor explorer reads the rows; a row has no rule of its own."""

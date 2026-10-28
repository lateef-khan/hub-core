# License: MIT

from frappe.model.document import Document


class PreferredContractor(Document):
	"""A contractor a dealer (Sales Partner) wants its jobs to go to first, with a priority and an optional area: a row
	of the Sales Partner's "Preferred Contractors" (`service/contractors`).

	The ranking reads the rows; a row has no rule of its own."""

# License: MIT

from frappe.model.document import Document


class RequiredSkill(Document):
	"""One skill a job needs, a must-have or a nice-to-have: a row of the visit's "Required Skills" (`service/contractors`).

	The ranking reads the rows; a row has no rule of its own."""

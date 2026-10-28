# License: MIT

from frappe.model.document import Document


class ServiceSkill(Document):
	"""One skill a job can need and a contractor can have, such as a model it is certified to repair or a trade.

	The list is the company's. A skill with a Model is a model skill: a visit of that model needs it
	(`service/contractors/visit_skills.py`)."""

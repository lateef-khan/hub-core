# License: MIT

from frappe.model.document import Document


class WarrantyCoverageComponent(Document):
	"""A row of a Warranty Coverage's Components: until when it covers one component of the unit, or for life."""

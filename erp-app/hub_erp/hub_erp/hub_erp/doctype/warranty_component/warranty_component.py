# License: MIT

from frappe.model.document import Document

from hub_erp.service import components


class WarrantyComponent(Document):
	"""One part of a unit that a warranty covers on its own terms, such as a frame or a motor. The list is the company's
	data: Hub Core names none of them.

	A component lists the Items it covers (a spare part, or a service Item such as the labor) in its Items and Item
	Groups tables (`components.py`); an Item is in one component at most."""

	def validate(self):
		components.check_component(self)

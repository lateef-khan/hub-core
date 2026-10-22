# License: MIT

from frappe.model.document import Document


class RMAItem(Document):
	"""One unit, or one quantity, on an RMA, with the RMA Type that says what happens to it.

	The fields from "Progress" on are filled by the RMA buttons and by the documents they make
	(`hub_erp.service.rma`); a row has no rule of its own."""

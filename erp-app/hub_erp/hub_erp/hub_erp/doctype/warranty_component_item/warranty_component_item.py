# License: MIT

from frappe.model.document import Document


class WarrantyComponentItem(Document):
	"""One row of a Warranty Component's Items: an Item the component covers, or, with Is Excluded, one it does not.

	The component reads the rows (`hub_erp.service.components`); a row has no rule of its own."""

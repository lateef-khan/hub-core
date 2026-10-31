# License: MIT

from frappe.model.document import Document


class WarrantyComponentItemGroup(Document):
	"""One row of a Warranty Component's Item Groups: a group whose Items the component covers, or, with Is Excluded, a
	group it does not.

	The component reads the rows (`hub_erp.service.components`); a row has no rule of its own."""

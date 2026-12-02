# License: MIT

from frappe.model.document import Document


class RMAType(Document):
	"""One kind of return a company handles, such as "Warranty exchange" or "Depot repair".

	Like the ERP's Stock Entry Type, the list is the company's and the `outcome` is fixed, because the buttons
	on the RMA act on it (`hub_erp.service.rma.actions`)."""

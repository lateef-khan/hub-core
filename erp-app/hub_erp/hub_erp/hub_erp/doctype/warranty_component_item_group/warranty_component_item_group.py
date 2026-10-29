# License: MIT

from frappe.model.document import Document


class WarrantyComponentItemGroup(Document):
	"""A row of a Warranty Component's Item Groups: a part in this group, or in a group under it, falls under the
	component."""

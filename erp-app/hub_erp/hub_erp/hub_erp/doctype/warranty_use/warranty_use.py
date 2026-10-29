# License: MIT

from frappe.model.document import Document


class WarrantyUse(Document):
	"""How a unit is used, such as at home or in a business, when an Item's warranty terms differ by use. The list is
	the company's; the Register dialog asks for it when a model's terms name more than one."""

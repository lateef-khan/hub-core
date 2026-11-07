# License: MIT

from frappe.model.document import Document


class TaxGroup(Document):
	"""A kind of goods the tax service taxes alike, such as "General goods" or "Freight".

	An Item, or an Item Group, names a Tax Group; the group's Tax Code is what the tax service gets for the item
	(`hub_erp.tax_service.tax_codes`). It has one code, for the provider chosen in Tax Service Settings, so a change of
	provider means typing the codes again on the groups. Items are never touched."""

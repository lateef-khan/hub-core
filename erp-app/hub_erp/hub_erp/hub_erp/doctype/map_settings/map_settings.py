# License: MIT

from frappe.model.document import Document

from hub_erp.maps import map_view


class MapSettings(Document):
	def validate(self):
		for row in self.map_doctypes:
			row.address_field = (row.address_field or "").strip()
			row.label_field = (row.label_field or "").strip()
			map_view.check_row(row)

	def on_update(self):
		map_view.sync_client_scripts(self.map_doctypes)

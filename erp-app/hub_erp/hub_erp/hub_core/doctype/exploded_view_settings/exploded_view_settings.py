# License: MIT

import frappe
from frappe.model.document import Document

from hub_erp.exploded_view import settings


class ExplodedViewSettings(Document):
	def validate(self):
		self.callout_field = (self.callout_field or "").strip()
		settings.check_field(self.callout_field)


@frappe.whitelist()
def get_choices() -> list[dict]:
	"""The form's list of BOM Item fields."""
	return settings.choices()

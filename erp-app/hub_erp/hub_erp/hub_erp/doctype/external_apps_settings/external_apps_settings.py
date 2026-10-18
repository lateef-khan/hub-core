# License: MIT

import frappe
from frappe.model.document import Document

from hub_erp.external_apps.settings_record import ROWS, app_from_row
from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.validate_apps import validate_apps


class ExternalAppsSettings(Document):
	def validate(self):
		try:
			validate_apps([app_from_row(row) for row in self.get(ROWS)])
		except AppListError as error:
			frappe.throw(str(error))

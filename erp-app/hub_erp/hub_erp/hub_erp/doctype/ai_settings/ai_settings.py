# License: MIT

import frappe
from frappe.model.document import Document

from hub_erp.ai_settings.model_servers import SERVERS_TABLE
from hub_erp.ai_settings.settings_check import problems
from hub_erp.ai_settings.types.server_row import ServerRow


class AISettings(Document):
	def validate(self):
		rows = [
			ServerRow(index=row.idx, address=(row.address or "").strip(), model=row.model or "")
			for row in self.get(SERVERS_TABLE) or []
		]
		found = problems(rows)

		if found:
			frappe.throw("<br>".join(found))

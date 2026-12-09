# License: MIT
"""TO BE DELETED when Open WebUI goes away, with `ai_jobs/switch.py`: the switch's Desk settings, one row per ERP
background job that makes AI calls (docs/agno/erp-jobs.md)."""

import frappe
from frappe import _
from frappe.model.document import Document


class AIJobSettings(Document):
	def validate(self):
		jobs = [row.job for row in self.ai_jobs]
		twice = sorted({job for job in jobs if jobs.count(job) > 1})

		if twice:
			frappe.throw(_("Each job has one row. These jobs have more: {0}").format(", ".join(twice)))

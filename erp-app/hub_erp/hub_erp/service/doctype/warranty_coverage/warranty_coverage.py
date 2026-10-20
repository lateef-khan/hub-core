# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from hub_erp.service import rule
from hub_erp.service.coverage import item_values, restamp
from hub_erp.service.sales import ended_source


class WarrantyCoverage(Document):
	"""One unit's coverage: parts until one date, labor until another, from one source.

	Submit makes it active; cancel voids it, with a reason. Nothing is deleted. The unit's Serial No keeps a
	copy of the latest end date (`coverage.restamp`)."""

	def validate(self):
		self.fill_end_dates()
		self.check_dates()
		self.status = self.status_now() if self.docstatus == 1 else None

	def fill_end_dates(self):
		"""With neither end date typed, they are the Item's periods counted from the start date."""
		if self.parts_end_date or self.labor_end_date or not (self.coverage_item and self.start_date):
			return
		periods = rule.periods_of(item_values(self.coverage_item))
		start = getdate(self.start_date)
		self.parts_end_date = rule.end_date(start, periods.parts_days)
		self.labor_end_date = rule.end_date(start, periods.labor_days)

	def check_dates(self):
		if not (self.parts_end_date or self.labor_end_date):
			frappe.throw(
				_("{0} gives no period. Set a Parts End Date or a Labor End Date.").format(self.coverage_item)
			)
		for label, end in (
			(_("Parts End Date"), self.parts_end_date),
			(_("Labor End Date"), self.labor_end_date),
		):
			if end and getdate(end) < getdate(self.start_date):
				frappe.throw(_("{0} cannot be before the Start Date.").format(label))

	def status_now(self) -> str:
		return rule.status_of(
			getdate(self.parts_end_date) if self.parts_end_date else None,
			getdate(self.labor_end_date) if self.labor_end_date else None,
			getdate(nowdate()),
		)

	def before_submit(self):
		if not self.serial_no:
			frappe.throw(_("Set the Serial No of the unit before submitting: a coverage is for one unit."))
		ended = ended_source(self.source_doctype, self.source_name, self.source_detail, self.coverage_item)
		if ended:
			frappe.throw(_("This coverage cannot be submitted: {0}").format(ended))

	def on_submit(self):
		restamp(self.serial_no)

	def before_cancel(self):
		if not (self.void_reason or "").strip():
			frappe.throw(_("Enter the Void Reason before cancelling a coverage, and save."))

	def on_cancel(self):
		self.db_set("status", rule.VOID, update_modified=False)
		if self.serial_no:
			restamp(self.serial_no)

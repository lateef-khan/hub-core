# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from hub_erp.service import rule, terms
from hub_erp.service.coverage import restamp
from hub_erp.service.dealers.settings import is_dealer
from hub_erp.service.types.component_end import ComponentEnd


class WarrantyCoverage(Document):
	"""One unit's coverage: each component of it (parts, labor, a frame...) until its own date or for life, from one
	source.

	Submit makes it active; cancel voids it, with a reason. A submitted coverage is never deleted. A draft is
	deleted when its source is cancelled or its plan line refunded (`coverage.void_by_source`); Frappe keeps it
	in Deleted Document. The unit's Serial No keeps a copy of the latest parts or labor end date (`coverage.restamp`).
	The Parts End Date and Labor End Date are the ends of the default Parts and Labor components, so the readers of the
	two dates read the same coverage as the Components table."""

	def validate(self):
		self.fill_components()
		self.fill_end_dates()
		self.check_dates()
		self.status = self.status_now() if self.docstatus == 1 else None
		if self.docstatus == 0:
			self.void_reason = None

	def fill_components(self):
		"""With no Components, they are the two end dates typed, as the default Parts and Labor; with neither typed,
		the Item's terms for the Use, counted from the start date."""
		if self.components or not (self.coverage_item and self.start_date):
			return
		defaults = terms.default_components(required=True)
		if self.parts_end_date or self.labor_end_date:
			typed = ((defaults.parts, self.parts_end_date), (defaults.labor, self.labor_end_date))
			ends = [ComponentEnd(component=name, end_date=getdate(end)) for name, end in typed if end]
		else:
			ends = rule.ends_of(getdate(self.start_date), terms.terms_of(self.coverage_item, self.pick_use()))
		for end in ends:
			self.append(
				"components",
				{"component": end.component, "end_date": end.end_date, "lifetime": int(end.lifetime)},
			)

	def pick_use(self) -> str | None:
		"""The Use the Item's terms are read for: the one set, which must be one the terms name, else the one for the
		customer's Customer Type (`rule.use_for`), else their first. A dealer's coverage takes the first, whatever the dealer's
		Customer Type is."""
		uses = terms.uses_of(self.coverage_item)
		if self.use and uses and self.use not in uses:
			frappe.throw(
				_("{0} has no terms for the use {1}. Its uses: {2}.").format(
					self.coverage_item, self.use, ", ".join(uses)
				)
			)
		if not self.use and uses:
			self.use = rule.use_for(
				uses, terms.use_types(uses), self.customer_type(), is_dealer(self.customer)
			)
		return self.use

	def customer_type(self) -> str | None:
		return frappe.db.get_value("Customer", self.customer, "customer_type") if self.customer else None

	def fill_end_dates(self):
		"""The Parts End Date and Labor End Date are the ends of the default components in the Components table."""
		if not self.components:
			return
		for row in self.components:
			if row.lifetime:
				row.end_date = None
		self.parts_end_date, self.labor_end_date = rule.default_ends(
			self.component_ends(), terms.default_components(required=True)
		)

	def component_ends(self) -> list[ComponentEnd]:
		return [
			ComponentEnd(
				component=row.component,
				end_date=getdate(row.end_date) if row.end_date else None,
				lifetime=bool(row.lifetime),
			)
			for row in self.components
		]

	def check_dates(self):
		if not (self.parts_end_date or self.labor_end_date or self.components):
			frappe.throw(
				_(
					"{0} gives no warranty. Add a Component, or set a Parts End Date or a Labor End Date."
				).format(self.coverage_item)
			)
		for row in self.components:
			if not (row.lifetime or row.end_date):
				frappe.throw(_("Row {0} of Components: set an End Date or tick Lifetime.").format(row.idx))
		for label, end in (
			(_("Parts End Date"), self.parts_end_date),
			(_("Labor End Date"), self.labor_end_date),
			*((_("Row {0} of Components").format(row.idx), row.end_date) for row in self.components),
		):
			if end and getdate(end) < getdate(self.start_date):
				frappe.throw(_("{0} cannot be before the Start Date.").format(label))

	def status_now(self) -> str:
		return rule.status_of(
			getdate(self.parts_end_date) if self.parts_end_date else None,
			getdate(self.labor_end_date) if self.labor_end_date else None,
			getdate(nowdate()),
			self.component_ends(),
		)

	def before_submit(self):
		if not self.serial_no:
			frappe.throw(_("Set the Serial No of the unit before submitting: a coverage is for one unit."))

	def on_submit(self):
		restamp(self.serial_no)

	def before_cancel(self):
		if not (self.void_reason or "").strip():
			frappe.throw(_("Enter the Void Reason before cancelling a coverage, and save."))

	def on_cancel(self):
		self.db_set("status", rule.VOID, update_modified=False)
		if self.serial_no:
			restamp(self.serial_no)

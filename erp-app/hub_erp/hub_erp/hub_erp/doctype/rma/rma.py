# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document

from hub_erp.service import claims, coverage
from hub_erp.service.rma import lines, rule


class RMA(Document):
	"""A return authorization: one customer's units coming back, and what happens to each (its RMA Type).

	Submit authorizes it. The buttons (`hub_erp.service.rma.actions`) and the documents they make
	(`hub_erp.service.rma.events`) fill the progress of each line, and `status` follows the lines."""

	def validate(self):
		before = self.get_doc_before_save()
		old_types = {row.name: row.rma_type for row in before.items} if before else {}
		serials = set()
		for row in self.items:
			self.check_unit(row, serials)
			self.check_type(row, old_types.get(row.name))
			self.check_sale(row)
		self.status = lines.status_for(self)

	def before_update_after_submit(self):
		before = self.get_doc_before_save()
		for old in before.items:
			row = self.get("items", {"name": old.name})
			if row and row[0].rma_type != old.rma_type:
				self.check_change(old, row[0])
				if (
					lines.type_values(old.rma_type).outcome in rule.CUSTOMER_KEPT
					and lines.type_values(row[0].rma_type).outcome not in rule.CUSTOMER_KEPT
				):
					row[0].received_qty, row[0].received_on = 0, None
		for row in self.items:
			self.fill_type(row)
		self.status = lines.status_for(self)

	def before_cancel(self):
		for row in self.items:
			made = [
				name
				for doctype, name in (
					(row.receipt_doctype, row.receipt_name),
					("Sales Invoice", row.credit_note),
					("Sales Order", row.sales_order),
					("Warranty Claim", row.warranty_claim),
					("Purchase Receipt", row.supplier_return),
				)
				if lines.is_live(doctype, name)
			]
			if made or row.received_on or row.returned_on:
				frappe.throw(
					_("Row {0}: delete or cancel {1} first. The unit has already moved.").format(
						row.idx, ", ".join(made) or _("what it recorded")
					)
				)

	def on_cancel(self):
		self.db_set("status", rule.CANCELLED, update_modified=False)
		claims.resolve_issue_of_rma(self.name, rule.CANCELLED)

	def fill_type(self, row):
		if not row.rma_type:
			return
		kind = lines.type_values(row.rma_type)
		row.outcome = kind.outcome
		row.receive_unit = kind.receive_unit

	def check_unit(self, row, serials: set):
		"""The unit: a serial names its Item and counts as one; a product with serial numbers needs one."""
		item = row.item_code
		if row.serial_no:
			item = row.item_code = frappe.db.get_value("Serial No", row.serial_no, "item_code")
			row.qty = 1
			if row.serial_no in serials:
				frappe.throw(_("Row {0}: {1} is on this RMA twice.").format(row.idx, row.serial_no))
			serials.add(row.serial_no)
			if not row.against_name:
				row.against_doctype, row.against_name = lines.sale_of(row.serial_no) or (None, None)
		elif item and frappe.get_cached_value("Item", item, "has_serial_no"):
			frappe.throw(_("Row {0}: enter the Serial No of the unit.").format(row.idx))
		if row.qty is None or row.qty <= 0:
			frappe.throw(_("Row {0}: Qty must be more than 0.").format(row.idx))
		row.coverage = (
			claims.coverage_line(coverage.resolve(row.serial_no, self.posting_date))
			if row.serial_no
			else None
		)

	def check_type(self, row, old_type):
		"""A new line, or one whose type changed, needs a type that is turned on."""
		self.fill_type(row)
		if row.rma_type and row.rma_type != old_type and lines.type_values(row.rma_type).disabled:
			frappe.throw(_("Row {0}: the RMA Type {1} is turned off.").format(row.idx, row.rma_type))

	def check_sale(self, row):
		"""The sale must be to this customer: ERPNext's returns check the same."""
		if row.against_name and row.against_doctype:
			customer = frappe.db.get_value(row.against_doctype, row.against_name, "customer")
			if customer and customer != self.customer:
				frappe.throw(
					_("Row {0}: {1} {2} sold to {3}, not to {4}.").format(
						row.idx, _(row.against_doctype), row.against_name, customer, self.customer
					)
				)

	def check_change(self, old, row):
		"""A Repair line can become a Replace or a Refund while its claim is open, and not once the unit went back."""
		claim_closed = bool(old.warranty_claim) and (
			frappe.db.get_value("Warranty Claim", old.warranty_claim, "status") == "Closed"
		)
		if not rule.can_change_type(
			lines.type_values(old.rma_type).outcome,
			lines.type_values(row.rma_type).outcome,
			claim_closed,
			bool(old.returned_on),
		):
			frappe.throw(
				_(
					"Row {0}: the RMA Type can change only from Repair to Replace or Refund, while the claim is open "
					"and the unit has not gone back."
				).format(row.idx)
			)
		if lines.type_values(row.rma_type).disabled:
			frappe.throw(_("Row {0}: the RMA Type {1} is turned off.").format(row.idx, row.rma_type))

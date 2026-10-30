# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document

from hub_erp.service import components

WARRANTY_COMPONENT = "Warranty Component"


class WarrantyComponent(Document):
	"""One part of a unit that a warranty covers on its own terms, such as its frame or its motor, or the labor to repair it.

	The list is the company's. One component of each kind is the default (`is_default`): an Item with no Warranty Terms
	gives its Warranty Period to the default Parts and its Warranty Labor Period to the default Labor, and a coverage's
	parts and labor answers are theirs. Ticking the default on one component unticks it on the other of its
	kind; the default itself cannot be unticked, moved to another kind or deleted, so a kind that has one keeps one.

	A Parts component lists the spare parts it covers in its Items and Item Groups tables (`components.py`); a part is in
	one component at most."""

	def validate(self):
		before = self.get_doc_before_save()
		if before and before.is_default and (not self.is_default or self.kind != before.kind):
			frappe.throw(
				_("{0} is the default {1} component. Tick Is Default on another one instead.").format(
					self.name, _(before.kind)
				)
			)
		components.check_component(self)

	def on_update(self):
		if not self.is_default:
			return
		for name in frappe.get_all(
			WARRANTY_COMPONENT,
			filters={"kind": self.kind, "is_default": 1, "name": ("!=", self.name)},
			pluck="name",
		):
			frappe.db.set_value(WARRANTY_COMPONENT, name, "is_default", 0)

	def on_trash(self):
		if self.is_default:
			frappe.throw(
				_("{0} is the default {1} component. Tick Is Default on another one first.").format(
					self.name, _(self.kind)
				)
			)

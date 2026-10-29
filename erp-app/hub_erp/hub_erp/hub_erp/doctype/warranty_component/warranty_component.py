# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document

WARRANTY_COMPONENT = "Warranty Component"
ITEM_GROUP_ROW = "Warranty Component Item Group"
LABOR = "Labor"


class WarrantyComponent(Document):
	"""One part of a unit that a warranty covers on its own terms, such as its frame or its motor, or the labor to repair it.

	The list is the company's. One component of each kind is the default (`is_default`): an Item with no Warranty Terms
	gives its Warranty Period to the default Parts and its Warranty Labor Period to the default Labor, and a coverage's
	parts and labor answers are theirs. Ticking the default on one component unticks it on the other of its kind; the
	default itself cannot be unticked, moved to another kind or deleted, so a kind that has one keeps one.

	A Parts component lists the Item Groups whose parts fall under it on a claim (`item_groups`, `terms.component_of_item`).
	A group is listed on one component only, so a part never falls under two."""

	def validate(self):
		before = self.get_doc_before_save()
		if before and before.is_default and (not self.is_default or self.kind != before.kind):
			frappe.throw(
				_("{0} is the default {1} component. Tick Is Default on another one instead.").format(
					self.name, _(before.kind)
				)
			)
		self.check_item_groups()

	def check_item_groups(self):
		# Labor is work, not a part: the table is hidden for it, so a component turned into Labor drops its groups.
		if self.kind == LABOR:
			self.item_groups = []
		seen = set()
		for row in self.item_groups:
			if row.item_group in seen:
				frappe.throw(
					_("Row {0} of Item Groups: {1} is listed already.").format(row.idx, row.item_group)
				)
			seen.add(row.item_group)
		if not seen:
			return
		for item_group, component in frappe.get_all(
			ITEM_GROUP_ROW,
			filters={
				"parenttype": WARRANTY_COMPONENT,
				"item_group": ("in", list(seen)),
				"parent": ("!=", self.name),
			},
			fields=["item_group", "parent"],
			as_list=True,
		):
			frappe.throw(_("The Item Group {0} is listed on {1} already.").format(item_group, component))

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

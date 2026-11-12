# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document

from hub_erp.shipping.fulfillment_points import on_type_change
from hub_erp.shipping.layouts import remove_tabs, rename_tabs, sync_tabs, tab_rows


class FulfillmentPoint(Document):
	"""One kind of outbound work, with its own queue: Ship (we pick, pack and send), Pickup (we pick and pack, the buyer
	collects) or Partner (a partner ships with our stock). Each line of a Sales Order goes to one point
	(`shipping/fulfillment_points.py`). Its warehouse, when it has one, is the warehouse of the stock lines that go to
	it (`shipping/point_warehouses.py`).

	Its type fixes its stages (`shipping/stage.py`). It chooses its steps (the part scan check of its pick sheets), and
	which stages show as tabs, their names and their order (`shipping/layouts.py`). Saving it makes its tabs again.
	Only a System Manager may change it, because Frappe lets only a System Manager change the layouts every user sees.

	It can be renamed in Desk with Frappe's own rename: Frappe moves every Link to it (the lines, the orders' Set
	Fulfillment Point, the Shipping Rules, the Partner Requests), and `after_rename` moves its tabs."""

	def validate(self):
		before = self.get_doc_before_save()
		type_changed = before is not None and before.fulfillment_type != self.fulfillment_type
		self.set("tabs", tab_rows(self.point_name, self.fulfillment_type, [] if type_changed else self.tabs))

		if self.disabled and self.is_default:
			frappe.throw(_("A disabled point cannot be the default."))

		names = [row.tab_name for row in self.tabs if row.show]
		if len(names) != len(set(names)):
			frappe.throw(_("Give each tab its own name."))

	def on_update(self):
		if self.is_default:
			for other in frappe.get_all(
				"Fulfillment Point", filters={"is_default": 1, "name": ("!=", self.name)}, pluck="name"
			):
				frappe.db.set_value("Fulfillment Point", other, "is_default", 0)

		sync_tabs(self.name, self.tabs, enabled=not self.disabled)

		before = self.get_doc_before_save()
		on_type_change(self.name, before.fulfillment_type if before else None, self.fulfillment_type)

	def before_rename(self, old, new, merge=False):
		if merge:
			frappe.throw(
				_(
					"A Fulfillment Point cannot be merged into another: its lines would keep the stages of its type."
				)
			)

	def after_rename(self, old, new, merge=False):
		rename_tabs(old, new, self.tabs, enabled=not self.disabled)

	def on_trash(self):
		remove_tabs(self.name)

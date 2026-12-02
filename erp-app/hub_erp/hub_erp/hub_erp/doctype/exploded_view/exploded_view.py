# License: MIT

import json

import frappe
from frappe import _
from frappe.model.document import Document

from hub_erp.exploded_view.rule import callout_key

CANCELLED = 2


class ExplodedView(Document):
	"""A drawing of a machine (a PDF) and the hotspots on it. Each hotspot is
	a box on the page, in PDF points, that carries the number printed at one callout. The numbers are matched to
	the lines of the machine's BOM by the BOM Item field named in Exploded View Settings (`view.read_view`)."""

	def validate(self):
		self.check_bom()
		self.check_hotspots()

	def on_update(self):
		from hub_erp.exploded_view import job  # here, not at the top: job loads the PDF libraries

		job.hide_unreadable_drawing(self)

	def check_bom(self):
		if not self.bom:
			return
		item, docstatus = frappe.db.get_value("BOM", self.bom, ["item", "docstatus"])
		if item != self.item:
			frappe.throw(_("{0} is the BOM of {1}, not of {2}.").format(self.bom, item, self.item))
		if docstatus == CANCELLED:
			frappe.throw(_("{0} is cancelled. Choose another BOM, or leave it empty.").format(self.bom))

	def check_hotspots(self):
		for row in self.hotspots:
			row.callout_number = callout_key(row.callout_number)
			if not row.callout_number:
				frappe.throw(_("Row {0}: the callout number is empty.").format(row.idx))
			if (row.w or 0) <= 0 or (row.h or 0) <= 0:
				frappe.throw(
					_("Row {0}: the box of callout {1} needs a width and a height above 0.").format(
						row.idx, row.callout_number
					)
				)
			self.check_anchors(row)
		if self.hotspots and not ((self.page_width or 0) > 0 and (self.page_height or 0) > 0):
			frappe.throw(_("Set the page width and height: the hotspots are in the points of that page."))

	@staticmethod
	def check_anchors(row):
		"""The anchors, when typed as text, must be JSON."""
		if isinstance(row.anchors, str) and row.anchors.strip():
			try:
				json.loads(row.anchors)
			except ValueError:
				frappe.throw(
					_("Row {0}: the anchors of callout {1} are not valid JSON.").format(
						row.idx, row.callout_number
					)
				)


def show_drawing(doc, method=None) -> None:
	"""Every document's `on_update` (hooks.py): puts back the Drawing (PDF) that `job.hide_unreadable_drawing` hid from
	the framework's attach hook, so the Version and the later hooks see it."""
	if doc.flags.hidden_drawing:
		doc.drawing = doc.flags.pop("hidden_drawing")

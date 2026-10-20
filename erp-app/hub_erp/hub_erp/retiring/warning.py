# License: MIT
"""Turning Allow Purchase off on an Item warns when orders for the part are still open.

ERPNext's Allow Purchase check (`is_purchase_item`) is what retires a part (see `rule.py`), and it also
blocks the Purchase Receipt and Purchase Invoice of a Purchase Order placed earlier, and the submit of a
draft. So a part should be retired after its open orders are received. The warning names the orders; it
does not stop the save. When the box was unticked, and by whom, is in the Item's Version history.
"""

import frappe
from frappe import _
from frappe.utils import get_link_to_form

PURCHASE_ORDER = "Purchase Order"
PURCHASE_ORDER_ITEM = "Purchase Order Item"
# A submitted Purchase Order that still has something to receive or bill. Completed, Closed, Cancelled and
# Delivered ones are done.
OPEN_STATUSES = ("To Receive and Bill", "To Receive", "To Bill", "On Hold")
SHOWN = 20


def warn_of_open_orders(doc, method=None) -> None:
	"""The `validate` hook of Item: shows the Purchase Orders still open for a part that was just retired."""
	if doc.is_new() or doc.is_purchase_item or not doc.has_value_changed("is_purchase_item"):
		return
	orders = _open_orders(doc.name)
	if orders:
		frappe.msgprint(
			_message(doc.name, orders), title=_("Open orders for a retiring part"), indicator="orange"
		)


def _open_orders(item_code: str) -> list[tuple[str, int]]:
	"""The Purchase Orders with a line of the Item that is a draft, or submitted and not done: (name, docstatus)."""
	orders = frappe.get_all(
		PURCHASE_ORDER,
		filters={
			"name": [
				"in",
				frappe.get_all(PURCHASE_ORDER_ITEM, filters={"item_code": item_code}, pluck="parent"),
			],
			"docstatus": ["<", 2],
		},
		fields=["name", "docstatus", "status"],
		order_by="creation",
	)
	return [
		(order.name, order.docstatus)
		for order in orders
		if order.docstatus == 0 or order.status in OPEN_STATUSES
	]


def _message(item_code: str, orders: list[tuple[str, int]]) -> str:
	links = [
		f"{get_link_to_form(PURCHASE_ORDER, name)} ({_('Draft') if docstatus == 0 else _('Submitted')})"
		for name, docstatus in orders[:SHOWN]
	]
	more = len(orders) - SHOWN
	return "<br>".join(
		[
			_(
				"Allow Purchase is now off for {0}, but these Purchase Orders still have it. "
				"ERPNext refuses to receive or bill a part that cannot be purchased, and to submit a draft with it. "
				"Receive and bill them first, or delete the drafts, or turn Allow Purchase on again."
			).format(frappe.bold(item_code)),
			*links,
			*([_("and {0} more").format(more)] if more > 0 else []),
		]
	)

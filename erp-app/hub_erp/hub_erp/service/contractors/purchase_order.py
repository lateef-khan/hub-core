# License: MIT
"""The Purchase Order of an accepted visit (the ERP's own buying flow: the order when the contractor accepts, the invoice
from the order).

When a contractor accepts a visit, `offers.answer` makes a native Purchase Order for it and submits it at once, as
Administrator. It is a record of what was agreed, not a payment: the contractor is paid on the Purchase Invoice, which
Accounts makes from the order. The lines follow the contractor's labor pricing (`pricing.order_lines`): the Visit Fee Item
once, and the Labor Hour Item for the hours estimated for this visit (the offer's `estimate_hours`), each at the price on
the contractor's Price List (`explorer.read_prices`: a price made for this contractor wins over one for every supplier).
The order takes the visit's company and project, and the ERP's default cost center. It is not emailed.

The order is made before anything else of the Accept is written, in the same request, so an order the ERP refuses leaves the
offer Offered and the visit as it was. No order can be made when the pricing is not set or a price it needs is missing
(`order_values` gives None): the Accept is then refused (`CannotAcceptOnline`).

When the office approves the contractor's result (`review.py`), the hours worked replace the estimated hours on the order's Labor
Hour line, with the ERP's own Update Items (`update_child_qty_rate`), for the hourly pay types (`change_labor_hours`).

When the visit is cancelled, or goes to another contractor, the order of the contractor that lost it is cancelled if
nothing is billed on it. Otherwise, or when the ERP refuses the cancel, it stays, and the visit's timeline says so
(`release`); the visit's save never fails because of the order.
"""

import json
from contextlib import contextmanager

import frappe
from erpnext.controllers.accounts_controller import update_child_qty_rate
from frappe import _
from frappe.utils import getdate, today

from hub_erp.service.contractors import explorer, pricing, settings

PURCHASE_ORDER = "Purchase Order"
PURCHASE_INVOICE_ITEM = "Purchase Invoice Item"
OFFER = "Assignment Offer"
TASK = "Task"
ADMINISTRATOR = "Administrator"
SAVEPOINT = "release_purchase_order"

CANCEL = "cancel"
KEEP = "keep"
NOTHING = "nothing"


class CannotAcceptOnline(Exception):
	"""The visit cannot be accepted in Field Service, a link or a button: the contractor has no price to order."""

	# The framework's status for a refused call (ValidationError's). Without it the framework would log the refusal as a server error.
	http_status_code = 417


def cannot_accept_text() -> str:
	return _("This job cannot be accepted online. Please call the office.")


def order_values(contractor: str, visit, hours: float) -> dict | None:
	"""The Purchase Order of `visit` for `contractor`, for `hours` of work, as the values of a new document. None when the
	contractor's pay type is not set or a price it needs is not on its Price List."""
	supplier, priced = explorer.priced_contractor(contractor, hours)
	lines = pricing.order_lines(
		supplier.labor_pricing or "", priced["visit_fee"], priced["hourly_rate"], hours
	)
	if lines is None:
		return None

	items = {pricing.FEE_LINE: settings.visit_fee_item(), pricing.HOUR_LINE: settings.labor_hour_item()}
	wanted_by = schedule_date(visit)

	return {
		"doctype": PURCHASE_ORDER,
		"supplier": contractor,
		"company": visit.get("company"),
		"transaction_date": today(),
		"schedule_date": wanted_by,
		"buying_price_list": supplier.default_price_list,
		# The prices are the ones just read; a pricing rule must not change them.
		"ignore_pricing_rule": 1,
		"items": [
			{
				"item_code": items[line.kind],
				"qty": line.qty,
				"rate": line.rate,
				"price_list_rate": line.rate,
				"schedule_date": wanted_by,
				"project": visit.get("project") or None,
			}
			for line in lines
		],
	}


def schedule_date(visit):
	"""The day the visit is wanted by: its planned end, else its planned start, and never before today (the ERP refuses an
	order wanted before it is made)."""
	planned = visit.get("exp_end_date") or visit.get("exp_start_date")
	now = getdate(today())

	return max(getdate(planned), now) if planned else now


@contextmanager
def administrator():
	"""The order belongs to Administrator, not to the contractor or the office person whose request makes it. Only the user
	is swapped (`frappe.set_user` would also empty the request's form data and session)."""
	previous = frappe.session.user
	frappe.session.user = ADMINISTRATOR
	try:
		yield
	finally:
		frappe.session.user = previous


def place(values: dict) -> str:
	"""Makes the order and submits it at once, as Administrator. Returns its name."""
	with administrator():
		order = frappe.get_doc(values)
		order.insert(ignore_permissions=True)
		order.submit()

	return order.name


def labor_rows(items, labor_item: str, hours: float) -> list[dict] | None:
	"""Every row of the order as Update Items takes it (it deletes a row it is not given), the Labor Hour row with `hours` as
	its quantity. None when the order has no such row."""
	rows = [
		{
			"docname": item.name,
			"item_code": item.item_code,
			"qty": hours if item.item_code == labor_item else item.qty,
			"rate": item.rate,
			"uom": item.uom,
			"conversion_factor": item.conversion_factor,
			"schedule_date": str(item.schedule_date),
			"description": item.description,
		}
		for item in items
	]

	return rows if any(item.item_code == labor_item for item in items) else None


def change_labor_hours(order: str, hours: float) -> bool:
	"""The order's Labor Hour line is for `hours`, changed as Administrator: the office person who approves the result may not
	change a Purchase Order. False, and nothing changed, when the order is not submitted or has no Labor Hour line."""
	with administrator():
		doc = frappe.get_doc(PURCHASE_ORDER, order)
		rows = labor_rows(doc.items, settings.labor_hour_item(), hours) if doc.docstatus == 1 else None

		if rows is None:
			return False

		update_child_qty_rate(PURCHASE_ORDER, json.dumps(rows), order)

	return True


def is_billed(order: str) -> bool:
	"""Whether a Purchase Invoice that is not cancelled bills the order."""
	return bool(frappe.db.exists(PURCHASE_INVOICE_ITEM, {"purchase_order": order, "docstatus": ("<", 2)}))


def release_action(docstatus: int, billed: bool) -> str:
	"""What a visit that left its contractor does with the contractor's order: a submitted order nothing is billed on is
	cancelled, a billed one stays, and any other is left alone."""
	if docstatus != 1:
		return NOTHING

	return KEEP if billed else CANCEL


def release(task: str, holder: str | None, why: str) -> None:
	"""The visit no longer belongs to the contractors but `holder` (None: to none): each other contractor that accepted it
	and has an order has the order cancelled, if nothing is billed on it, else kept. The visit's timeline says which, and
	`why` (the visit was cancelled or given to someone else)."""
	for offer in frappe.get_all(
		OFFER,
		filters={
			"reference_doctype": TASK,
			"reference_name": task,
			"status": "Accepted",
			"purchase_order": ("is", "set"),
		},
		fields=["name", "party", "purchase_order"],
		order_by="creation asc",
	):
		if offer.party == holder:
			continue

		order = offer.purchase_order
		action = release_action(frappe.db.get_value(PURCHASE_ORDER, order, "docstatus"), is_billed(order))
		if action == CANCEL:
			refusal = cancel(order)
			if refusal is None:
				text = _("Purchase Order {0} was cancelled. {1} Nothing was billed on it.").format(order, why)
			else:
				text = _("Purchase Order {0} was kept because the ERP could not cancel it: {1} {2}").format(
					order, refusal, why
				)
		elif action == KEEP:
			text = _("Purchase Order {0} was kept because it is billed. {1}").format(order, why)
		else:
			continue

		frappe.get_doc(TASK, task).add_comment("Info", text)


def cancel(order: str) -> str | None:
	"""Cancels the order as Administrator. Returns None, or why the ERP refused (the order is Closed or On Hold, a payment
	is linked to it, ...). A refusal must not stop the visit's save: what the cancel wrote is rolled back, and its error
	message is dropped, so the person sees no error dialog."""
	frappe.db.savepoint(SAVEPOINT)
	messages_before = len(frappe.local.message_log)
	try:
		with administrator():
			doc = frappe.get_doc(PURCHASE_ORDER, order)
			doc.flags.ignore_permissions = True
			doc.cancel()
	except Exception as refusal:  # noqa: BLE001 - see the docstring
		frappe.db.rollback(save_point=SAVEPOINT)
		del frappe.local.message_log[messages_before:]
		return str(refusal)

	return None

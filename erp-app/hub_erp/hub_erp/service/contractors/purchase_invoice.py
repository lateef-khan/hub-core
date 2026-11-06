# License: MIT
"""The Purchase Invoice of a contractor's job (ERPNext's own buying flow: the invoice is made from the job's Purchase Order).

The company makes the invoice (self-billing), so the contractor types no invoice number. The invoice is one per job.

Every Purchase Invoice goes through `check_purchase_invoice`, whatever made it (Desk, the API, or the Supplier portal's own
Make Purchase Invoice), because hiding a button stops no route.
"""

import frappe
from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice as map_order
from frappe import _

from hub_erp.service import visits
from hub_erp.service.contractors import review

PURCHASE_ORDER = "Purchase Order"
PURCHASE_INVOICE = "Purchase Invoice"
PURCHASE_INVOICE_ITEM = "Purchase Invoice Item"
OFFER = "Contractor Offer"
TASK = "Task"
ACCEPTED = "Accepted"


def visit_of(order: str):
	"""The offer (its `reference_name` is the visit, its `contractor` the one that accepted) whose Purchase Order is `order`, or
	None when the order is not a contractor job's."""
	offers = frappe.get_all(
		OFFER,
		filters={"purchase_order": order, "reference_doctype": TASK, "status": ACCEPTED},
		fields=["reference_name", "contractor"],
		order_by="creation desc",
		limit=1,
	)

	return offers[0] if offers else None


def check_purchase_invoice(doc, method=None) -> None:
	"""The `validate` hook of Purchase Invoice: an invoice of a Purchase Order that belongs to a contractor's job is refused
	until the office approved the job's result, and when another invoice that is not cancelled bills the job already (one
	invoice per job; the office adds extra lines, such as parking, to that one). A return invoice is not checked."""
	if doc.is_return:
		return

	for order in dict.fromkeys(item.purchase_order for item in doc.items if item.purchase_order):
		offer = visit_of(order)
		if offer is None:
			continue

		visit = frappe.db.get_value(TASK, offer.reference_name, ["status", "contractor"], as_dict=True)
		if not visit or visit.status != visits.COMPLETED or visit.contractor != offer.contractor:
			frappe.throw(
				_(
					"Purchase Order {0} is for visit {1}, which the office has not approved. Approve the result on the visit first."
				).format(order, offer.reference_name),
				frappe.ValidationError,
			)

		frappe.db.get_value(PURCHASE_ORDER, order, "name", for_update=True)
		earlier = invoices_of(order, except_name=doc.name)
		if earlier:
			frappe.throw(
				_(
					"Purchase Invoice {0} already bills visit {1}. Open it and add the lines to it: a job has one invoice."
				).format(earlier[0], offer.reference_name),
				frappe.ValidationError,
			)


def invoices_of(order: str, except_name: str | None = None) -> list[str]:
	"""The Purchase Invoices that bill the order and are not cancelled or returns, but `except_name`. The caller locks the
	order's row first, so two invoices made at the same time for one job wait for each other; the read locks too, because a
	plain read sees the transaction's first snapshot, not the invoice the other one committed."""
	invoice, line = frappe.qb.DocType(PURCHASE_INVOICE), frappe.qb.DocType(PURCHASE_INVOICE_ITEM)
	names = (
		frappe.qb.from_(invoice)
		.join(line)
		.on(line.parent == invoice.name)
		.select(invoice.name, invoice.creation)
		.where((line.purchase_order == order) & (invoice.docstatus < 2) & (invoice.is_return == 0))
		.distinct()
		.orderby(invoice.creation)
		.for_update()
		.run(pluck="name")
	)

	return [name for name in names if name != except_name]


@frappe.whitelist(methods=["POST"])
def make_purchase_invoice(task: str) -> dict:
	"""The button "Make Purchase Invoice" of an approved contractor job: a draft invoice from the job's Purchase Order, made with
	ERPNext's own mapper, for the office to check, add lines to and submit. A job that has an invoice already opens that one.
	Needs the right to read the Task and to create a Purchase Invoice. Returns the invoice's name as `purchase_invoice`, and
	`made`: whether it is new."""
	frappe.db.get_value(TASK, task, "name", for_update=True)
	doc = frappe.get_doc(TASK, task)
	doc.check_permission("read")
	frappe.has_permission(PURCHASE_INVOICE, "create", throw=True)

	if not doc.contractor or doc.status != visits.COMPLETED:
		frappe.throw(_("{0} is not an approved contractor job.").format(task), frappe.ValidationError)

	order = review.order_of(task, doc.contractor)
	if not order:
		frappe.throw(_("{0} has no Purchase Order.").format(task), frappe.ValidationError)

	earlier = invoices_of(order)
	if earlier:
		return {"purchase_invoice": earlier[0], "made": False}

	invoice = map_order(order)
	invoice.insert()

	return {"purchase_invoice": invoice.name, "made": True}

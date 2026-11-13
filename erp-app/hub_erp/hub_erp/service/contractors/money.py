# License: MIT
"""The Purchase Orders and Purchase Invoices a contractor user reads on ERPNext's own portal rows, `/purchase-orders` and
`/purchase-invoices` (the Vue pages of `frontend/src/pages/contractor_money/`, served by `money_page.py`). Read only: nothing
here makes or changes an order, an invoice or a payment.

ERPNext's own portal rules decide what the person may read, and this file is the one place that calls them, so an
ERPNext update that renames one breaks this file and no other (see docs/service/contractor-money.md):

- Which documents: `get_parents_for_user("Supplier")`, every Supplier whose Portal Users hold the person, contractor or
  not, since these pages replace ERPNext's for the person and must show what ERPNext showed. ERPNext's own list
  (`get_transaction_list`) reads the same Suppliers, but it ignores a filter on docstatus (so it would list drafts) and
  keeps only the fields of its own row, so the lists here query by those Suppliers.
- One document: `frappe.has_website_permission(doc)`, ERPNext's hook for Purchase Order and Purchase Invoice.
- The PDF is Frappe's print view (`/printview`), which asks the same rule.

Payment Entry has no portal rule in ERPNext. `payments_of` is the one narrow read of Payment Entries: those that
reference an invoice the person may read, with the date, the reference no. (the check) and the amount. A Journal Entry
payment is not read, so such an invoice shows only "Paid".

A job is tied to an order by the Assignment Offer (`purchase_order`, `reference_name`); an invoice is tied to a job through
its order (PR 4 added no field for the visit on either document).
"""

from datetime import timedelta

import frappe
from erpnext.controllers.website_list_for_contact import get_parents_for_user
from frappe import _
from frappe.utils import cint, getdate, today

from hub_erp.search import engine
from hub_erp.service import field_jobs, phone_visit
from hub_erp.service.contractors import offer_flow
from hub_erp.service.contractors.contractor_user import check_contractor

PURCHASE_ORDER = "Purchase Order"
PURCHASE_INVOICE = "Purchase Invoice"
PURCHASE_INVOICE_ITEM = "Purchase Invoice Item"
PAYMENT_ENTRY = "Payment Entry"
PAYMENT_ENTRY_REFERENCE = "Payment Entry Reference"
OFFER = "Assignment Offer"
TASK = "Task"
SUPPLIER = "Supplier"
CUSTOMER = "Customer"
ITEM = "Item"

SUBMITTED = 1
PAID = "Paid"
PAYMENT_DAYS = 30

ORDER_TABS = {
	"to_bill": {"status": ("in", ["To Receive and Bill", "To Bill"])},
	"billed": {"per_billed": (">=", 100)},
}
INVOICE_TABS = {
	"not_paid": {"outstanding_amount": (">", 0)},
	"paid": {"status": PAID},
	"all": {},
}

ORDER_FIELDS = [
	"name",
	"transaction_date",
	"grand_total",
	"rounded_total",
	"disable_rounded_total",
	"currency",
	"per_billed",
]
INVOICE_FIELDS = [
	"name",
	"posting_date",
	"due_date",
	"grand_total",
	"rounded_total",
	"disable_rounded_total",
	"currency",
	"status",
	"outstanding_amount",
]


def suppliers_of() -> list[str]:
	"""The Suppliers whose money the caller may read: ERPNext's answer for the person, every Supplier whose Portal Users
	hold them, contractor or not. A person with no contractor is refused."""
	check_contractor()

	return get_parents_for_user("Supplier")


def refuse_invoice() -> None:
	frappe.throw(_("This invoice is not yours."), frappe.PermissionError)


def refuse_order() -> None:
	frappe.throw(_("This purchase order is not yours."), frappe.PermissionError)


def amount_of(row) -> float:
	"""The total ERPNext shows: the rounded total unless the document turns rounding off."""
	return row.rounded_total if row.rounded_total and not row.disable_rounded_total else row.grand_total


def page_start(start) -> int:
	return max(cint(start), 0)


# Jobs


def job_orders(suppliers: list[str], search: str | None) -> list[str]:
	"""The Purchase Orders whose job the Task search rule finds by `search` (`portal.matching`: the start of the job's number,
	serial no, claim or customer, or the customer's name). None are found when there is no search. A job the office took away
	is found only by the start of its number, which its row shows."""
	text = (search or "").strip()
	if not text:
		return []

	offers = frappe.get_all(
		OFFER,
		filters={
			"party_type": SUPPLIER,
			"party": ("in", suppliers),
			"reference_doctype": TASK,
			"status": offer_flow.ACCEPTED,
			"purchase_order": ("is", "set"),
		},
		fields=["reference_name", "purchase_order"],
	)
	tasks = list(dict.fromkeys(offer.reference_name for offer in offers))
	ours = frappe.get_all(
		TASK, filters={"name": ("in", tasks), "contractor": ("in", suppliers)}, pluck="name"
	)
	by_number = (
		engine.by_number(
			TASK, text, filters=[[TASK, "name", "in", tasks]], limit=len(tasks), ignore_permissions=True
		)
		if tasks
		else []
	)
	found = set(field_jobs.matching(ours, text)) | {row["name"] for row in by_number}

	return list(dict.fromkeys(offer.purchase_order for offer in offers if offer.reference_name in found))


def jobs_of(orders: list[str], suppliers: list[str]) -> dict[str, dict]:
	"""The job of each Purchase Order that has one, by the order's name: the visit's number, the customer, the unit (its
	model) and the visit day. The customer is left out for a job the office took from the contractor."""
	orders = [order for order in orders if order]
	if not orders:
		return {}

	offers = frappe.get_all(
		OFFER,
		filters={
			"purchase_order": ("in", orders),
			"reference_doctype": TASK,
			"status": offer_flow.ACCEPTED,
		},
		fields=["purchase_order", "reference_name"],
		order_by="creation desc",
	)
	tasks = {
		task.name: task
		for task in frappe.get_all(
			TASK,
			filters={"name": ("in", [offer.reference_name for offer in offers])},
			fields=["name", "customer", "item_code", "exp_start_date", "contractor"],
		)
	}
	customers = field_jobs.names_of(CUSTOMER, "customer_name", {task.customer for task in tasks.values()})
	items = field_jobs.names_of(ITEM, "item_name", {task.item_code for task in tasks.values()})

	jobs = {}
	for offer in offers:
		task = tasks.get(offer.reference_name)
		if task is None or offer.purchase_order in jobs:
			continue

		ours = task.contractor in suppliers
		jobs[offer.purchase_order] = {
			"task": task.name,
			"customer_name": (customers.get(task.customer) or task.customer) if ours else None,
			"unit": items.get(task.item_code) or task.item_code,
			"visit_day": getdate(task.exp_start_date) if task.exp_start_date else None,
		}

	return jobs


# Purchase Orders


@frappe.whitelist()
def my_orders(tab: str = "to_bill", start: int = 0, search: str | None = None) -> dict:
	"""The submitted Purchase Orders of the caller's Suppliers, the newest first, a page at a time: the orders ERPNext
	still has to bill (`to_bill`: status To Receive and Bill or To Bill, so not Closed or On Hold) or fully billed
	(`billed`). `search` is the start of an order's number, or its job (`job_orders`)."""
	suppliers = suppliers_of()
	if tab not in ORDER_TABS:
		frappe.throw(_("Unknown tab."), frappe.ValidationError)

	text = (search or "").strip()
	or_filters = []
	if text:
		or_filters.append(engine.number_filter(PURCHASE_ORDER, text))
		by_job = job_orders(suppliers, text)
		if by_job:
			or_filters.append([PURCHASE_ORDER, "name", "in", by_job])

	rows = frappe.get_all(
		PURCHASE_ORDER,
		filters={"supplier": ("in", suppliers), "docstatus": SUBMITTED, **ORDER_TABS[tab]},
		or_filters=or_filters or None,
		fields=ORDER_FIELDS,
		order_by="transaction_date desc, creation desc",
		limit_start=page_start(start),
		limit_page_length=phone_visit.PAGE_SIZE + 1,
	)
	page = rows[: phone_visit.PAGE_SIZE]
	jobs = jobs_of([row.name for row in page], suppliers)

	return {
		"orders": [
			{
				"name": row.name,
				"transaction_date": row.transaction_date,
				"amount": amount_of(row),
				"currency": row.currency,
				"per_billed": row.per_billed,
				"job": jobs.get(row.name),
			}
			for row in page
		],
		"has_more": len(rows) > phone_visit.PAGE_SIZE,
	}


@frappe.whitelist()
def get_order(name: str) -> dict:
	"""One order, for its page: the lines, the job and the invoices that bill it. Another company's order, a draft, a
	cancelled one, one that is not there and one that ERPNext's own rule does not let the person read all get the same
	refusal."""
	suppliers = suppliers_of()
	found = frappe.db.get_value(PURCHASE_ORDER, name, ["supplier", "docstatus"], as_dict=True)
	if not found or found.docstatus != SUBMITTED or found.supplier not in suppliers:
		refuse_order()

	# ERPNext's own rule for one document, asked on top of the Supplier check above.
	doc = frappe.get_doc(PURCHASE_ORDER, name)
	if not frappe.has_website_permission(doc):
		refuse_order()

	billing = frappe.get_all(
		PURCHASE_INVOICE_ITEM,
		filters={"purchase_order": name},
		pluck="parent",
		parent_doctype=PURCHASE_INVOICE,
	)
	invoices = frappe.get_all(
		PURCHASE_INVOICE,
		filters={
			"name": ("in", list(dict.fromkeys(billing))),
			"supplier": ("in", suppliers),
			"docstatus": SUBMITTED,
		},
		order_by="posting_date desc, creation desc",
		pluck="name",
	)

	return {
		"name": doc.name,
		"status": doc.status,
		"transaction_date": doc.transaction_date,
		"amount": amount_of(doc),
		"currency": doc.currency,
		"per_billed": doc.per_billed,
		"lines": [
			{"item_name": item.item_name, "qty": item.qty, "rate": item.rate, "amount": item.amount}
			for item in doc.items
		],
		"job": jobs_of([name], suppliers).get(name),
		"invoices": invoices,
	}


# Purchase Invoices


def orders_of_invoices(names: list[str]) -> dict[str, list[str]]:
	"""The Purchase Orders each invoice bills, by the invoice's name."""
	if not names:
		return {}

	orders = {}
	for item in frappe.get_all(
		PURCHASE_INVOICE_ITEM,
		filters={"parent": ("in", names), "purchase_order": ("is", "set")},
		fields=["parent", "purchase_order"],
		order_by="idx asc",
		parent_doctype=PURCHASE_INVOICE,
	):
		orders.setdefault(item.parent, []).append(item.purchase_order)

	return orders


def payments_of(names: list[str], suppliers: list[str], since=None) -> dict[str, list[dict]]:
	"""The submitted Payment Entries that pay the invoices of `names`, by the invoice's name: the payment's date,
	reference no. (the check no.) and total, and the part of it that pays this invoice. The one read of Payment Entries
	here: only invoices the caller's Suppliers own are looked at, whatever `names` holds, and a Journal Entry payment is not
	read. `since` leaves out payments made before that date."""
	if not names:
		return {}

	readable = frappe.get_all(
		PURCHASE_INVOICE,
		filters={"name": ("in", names), "supplier": ("in", suppliers), "docstatus": SUBMITTED},
		pluck="name",
	)
	if not readable:
		return {}

	references = frappe.get_all(
		PAYMENT_ENTRY_REFERENCE,
		filters={"reference_doctype": PURCHASE_INVOICE, "reference_name": ("in", readable)},
		fields=["parent", "reference_name", "allocated_amount"],
		parent_doctype=PAYMENT_ENTRY,
	)
	filters = {
		"name": ("in", [reference.parent for reference in references]),
		"docstatus": SUBMITTED,
		"payment_type": "Pay",
	}
	if since is not None:
		filters["posting_date"] = (">=", since)

	entries = {
		entry.name: entry
		for entry in frappe.get_all(
			PAYMENT_ENTRY, filters=filters, fields=["name", "posting_date", "reference_no", "paid_amount"]
		)
	}

	payments = {}
	for reference in references:
		entry = entries.get(reference.parent)
		if entry is None:
			continue

		of_invoice = payments.setdefault(reference.reference_name, {})
		if entry.name in of_invoice:
			of_invoice[entry.name]["allocated"] += reference.allocated_amount
			continue

		of_invoice[entry.name] = {
			"payment": entry.name,
			"paid_on": entry.posting_date,
			"check_no": entry.reference_no or None,
			"amount": entry.paid_amount,
			"allocated": reference.allocated_amount,
		}

	return {invoice: list(of_invoice.values()) for invoice, of_invoice in payments.items()}


def last_payment(payments: list[dict]) -> dict | None:
	return max(payments, key=lambda payment: (payment["paid_on"], payment["payment"])) if payments else None


@frappe.whitelist()
def my_invoices(tab: str = "not_paid", start: int = 0, search: str | None = None) -> dict:
	"""The submitted Purchase Invoices of the caller's Suppliers, the newest first, a page at a time: the ones with money
	owed (`not_paid`), the paid ones (`paid`) or all. A draft or cancelled invoice is not listed. `search` is the start of an invoice's
	number, or its job (`job_orders`)."""
	suppliers = suppliers_of()
	if tab not in INVOICE_TABS:
		frappe.throw(_("Unknown tab."), frappe.ValidationError)

	text = (search or "").strip()
	or_filters = []
	if text:
		or_filters.append(engine.number_filter(PURCHASE_INVOICE, text))
		by_orders = job_orders(suppliers, text)
		by_job = (
			frappe.get_all(
				PURCHASE_INVOICE_ITEM,
				filters={"purchase_order": ("in", by_orders)},
				pluck="parent",
				parent_doctype=PURCHASE_INVOICE,
			)
			if by_orders
			else []
		)
		if by_job:
			or_filters.append([PURCHASE_INVOICE, "name", "in", by_job])

	rows = frappe.get_all(
		PURCHASE_INVOICE,
		filters={"supplier": ("in", suppliers), "docstatus": SUBMITTED, **INVOICE_TABS[tab]},
		or_filters=or_filters or None,
		fields=INVOICE_FIELDS,
		order_by="posting_date desc, creation desc",
		limit_start=page_start(start),
		limit_page_length=phone_visit.PAGE_SIZE + 1,
	)
	page = rows[: phone_visit.PAGE_SIZE]

	names = [row.name for row in page]
	orders = orders_of_invoices(names)
	jobs = jobs_of([order for each in orders.values() for order in each], suppliers)
	payments = payments_of(names, suppliers)

	return {
		"invoices": [invoice_row(row, jobs, orders, payments) for row in page],
		"has_more": len(rows) > phone_visit.PAGE_SIZE,
	}


def invoice_row(row, jobs: dict, orders: dict, payments: dict) -> dict:
	paid = last_payment(payments.get(row.name, []))
	job = next((jobs[order] for order in orders.get(row.name, []) if order in jobs), None)

	return {
		"name": row.name,
		"posting_date": row.posting_date,
		"due_date": row.due_date,
		"amount": amount_of(row),
		"outstanding_amount": row.outstanding_amount,
		"currency": row.currency,
		"status": row.status,
		"paid_on": paid["paid_on"] if paid else None,
		"check_no": paid["check_no"] if paid else None,
		"job": job,
	}


@frappe.whitelist()
def invoice_totals() -> dict:
	"""The three numbers above the Invoices tab: what is owed, what of it is late, and what was paid in the last 30 days (the
	parts of Payment Entries that pay the caller's invoices, dated in those days)."""
	suppliers = suppliers_of()
	invoices = frappe.get_all(
		PURCHASE_INVOICE,
		filters={"supplier": ("in", suppliers), "docstatus": SUBMITTED},
		fields=["name", "outstanding_amount", "due_date"],
	)

	day = getdate(today())
	owed = [invoice for invoice in invoices if invoice.outstanding_amount > 0]
	paid = payments_of(
		[invoice.name for invoice in invoices], suppliers, since=day - timedelta(days=PAYMENT_DAYS)
	)

	return {
		"not_paid": sum(invoice.outstanding_amount for invoice in owed),
		"overdue": sum(
			invoice.outstanding_amount
			for invoice in owed
			if invoice.due_date and getdate(invoice.due_date) < day
		),
		"paid_last_30_days": sum(payment["allocated"] for each in paid.values() for payment in each),
		"currency": frappe.db.get_default("currency"),
	}


@frappe.whitelist()
def get_invoice(name: str) -> dict:
	"""One invoice, for its page: the lines, the job and the payments. Another company's invoice, a draft, a cancelled one,
	one that is not there and one that ERPNext's own rule does not let the person read all get the same refusal."""
	suppliers = suppliers_of()
	found = frappe.db.get_value(PURCHASE_INVOICE, name, ["supplier", "docstatus"], as_dict=True)
	if not found or found.docstatus != SUBMITTED or found.supplier not in suppliers:
		refuse_invoice()

	# ERPNext's own rule for one document, asked on top of the Supplier check above.
	doc = frappe.get_doc(PURCHASE_INVOICE, name)
	if not frappe.has_website_permission(doc):
		refuse_invoice()

	orders = orders_of_invoices([name]).get(name, [])
	jobs = jobs_of(orders, suppliers)
	order = next((order for order in orders if order in jobs), None)
	payments = payments_of([name], suppliers).get(name, [])

	return {
		"name": doc.name,
		"status": doc.status,
		"posting_date": doc.posting_date,
		"due_date": doc.due_date,
		"amount": amount_of(doc),
		"outstanding_amount": doc.outstanding_amount,
		"currency": doc.currency,
		"lines": [
			{"item_name": item.item_name, "qty": item.qty, "rate": item.rate, "amount": item.amount}
			for item in doc.items
		],
		"job": {**jobs[order], "purchase_order": order} if order else None,
		"payments": also_paid(name, payments, suppliers),
	}


def also_paid(name: str, payments: list[dict], suppliers: list[str]) -> list[dict]:
	"""The payments of the invoice for the payment card, each with the other invoices it pays, as long as the person may read
	those."""
	others = {}
	if payments:
		references = frappe.get_all(
			PAYMENT_ENTRY_REFERENCE,
			filters={
				"parent": ("in", [payment["payment"] for payment in payments]),
				"reference_doctype": PURCHASE_INVOICE,
				"reference_name": ("!=", name),
			},
			fields=["parent", "reference_name"],
			order_by="idx asc",
			parent_doctype=PAYMENT_ENTRY,
		)
		readable = set(
			frappe.get_all(
				PURCHASE_INVOICE,
				filters={
					"name": ("in", [reference.reference_name for reference in references]),
					"supplier": ("in", suppliers),
					"docstatus": SUBMITTED,
				},
				pluck="name",
			)
		)
		for reference in references:
			also_pays = others.setdefault(reference.parent, [])
			if reference.reference_name in readable and reference.reference_name not in also_pays:
				also_pays.append(reference.reference_name)

	return [
		{
			"payment": payment["payment"],
			"paid_on": payment["paid_on"],
			"check_no": payment["check_no"],
			"amount": payment["amount"],
			"also_pays": others.get(payment["payment"], []),
		}
		for payment in sorted(payments, key=lambda each: (each["paid_on"], each["payment"]), reverse=True)
	]

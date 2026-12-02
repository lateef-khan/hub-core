# License: MIT
"""The Purchase Orders and Purchase Invoices a contractor user reads on the ERP's own portal rows, `/purchase-orders` and
`/purchase-invoices` (the Vue pages of `frontend/src/pages/contractor_money/`, served by `money_page.py`). Read only: nothing
here makes or changes an order, an invoice or a payment.

The ERP's own portal rules decide what the person may read, and this file is the one place that calls them, so an
ERP update that renames one breaks this file and no other (see docs/erp-app/service/contractor-money.md). The people are
those the ERP shows the two rows to (`money_viewer.py`):

- Which documents, for a Supplier user: `get_parents_for_user("Supplier")`, every Supplier whose Portal Users hold the
  person, contractor or not, since these pages replace the ERP's for the person and must show what the ERP showed.
  The ERP's own list (`get_transaction_list`) reads the same Suppliers, but it ignores a filter on docstatus (so it would
  list drafts) and keeps only the fields of its own row, so the lists here query by those Suppliers.
- Which documents, for a desk user: the ERP's list reads them by the user's own rights (`frappe.get_list`), whatever
  Supplier they belong to, and so do the lists here (`records`). A desk user's job is shown only for a Task their rights
  let them read.
- Which jobs: a job is Hub Core's, so a Supplier user is shown the jobs of their Suppliers that are still contractors
  (`job_contractors`); a Supplier the office disabled or moved out of the contractor group shows no job.
- One document, for everyone: `frappe.has_website_permission(doc)`, the ERP's hook for Purchase Order and Purchase
  Invoice, which passes a person only for a Supplier whose Portal Users hold them, a desk user included.
- The PDF is the framework's print view (`/printview`), which asks the same rule.

Payment Entry has no portal rule in the ERP. A Supplier user reads Payment Entries only through the narrow reads here
(`payment_entries`): those that reference an invoice the person may read, with the date, the reference no. (the check) and
the amount. A desk user reads them by their own rights. A Journal Entry payment is not read, so such an invoice shows only
"Paid".

A job is tied to an order by the Assignment Offer (`purchase_order`, `reference_name`); an invoice is tied to a job through
its order (PR 4 added no field for the visit on either document).
"""

from datetime import timedelta

import frappe
from erpnext.controllers.website_list_for_contact import get_parents_for_user
from frappe import _
from frappe.utils import cint, getdate, today

from hub_erp.search import engine
from hub_erp.search.rule import SearchRule, Through
from hub_erp.service import field_jobs, phone_visit
from hub_erp.service.contractors import contractor_user, offer_flow
from hub_erp.service.contractors.money_viewer import check_viewer, is_desk_user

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

# A desk user's search finds an order through its job: the Task that the order's accepted Assignment Offer points at, found
# by the Task search rule. The offer is the linking record, and the database follows it in the same query as the list.
ORDERS_BY_JOB = SearchRule(
	PURCHASE_ORDER,
	number=False,
	through=(
		Through(
			OFFER,
			"purchase_order",
			TASK,
			"reference_name",
			(("party_type", SUPPLIER), ("reference_doctype", TASK), ("status", offer_flow.ACCEPTED)),
		),
	),
)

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
	"""The Suppliers whose Portal Users hold the caller: the ERP's answer for the person, contractor or not. A person
	who is shown neither portal row is refused."""
	check_viewer()

	return get_parents_for_user("Supplier")


def listed_suppliers() -> list[str] | None:
	"""The Suppliers a list reads: `suppliers_of`, but None for a desk user, whose lists are read by their own rights."""
	suppliers = suppliers_of()

	return None if is_desk_user() else suppliers


def records(doctype: str, suppliers: list[str] | None, filters: dict, *, condition=None, **read) -> list:
	"""The documents of `doctype` that pass `filters` and that the caller's list may show. A Supplier user reads the
	documents of their Suppliers past their own rights, as the ERP's portal list does. A desk user (`suppliers` is None)
	reads them by their own rights, as the ERP's list does for them. `condition` is a search condition of the query builder
	(`desk_search`) that goes into the same read."""
	if suppliers is None:
		return frappe.get_list(doctype, filters=with_condition(doctype, filters, condition), **read)

	return frappe.get_all(
		doctype,
		filters=with_condition(doctype, {**filters, "supplier": ("in", suppliers)}, condition),
		**read,
	)


def with_condition(doctype: str, filters: dict, condition) -> dict | list:
	"""`filters`, and `condition` too when there is one: the framework's `filters` hold a condition of the query builder among the
	filter rows."""
	if condition is None:
		return filters

	return [*engine.as_filter_list(doctype, filters), condition]


def job_contractors() -> list[str] | None:
	"""The Suppliers whose jobs the caller is shown: the caller's Suppliers that are still contractors (`contractors_of`), or
	None for a desk user, who is shown the jobs whose Task their rights let them read."""
	return None if is_desk_user() else contractor_user.contractors_of()


def by_own_rights(doctype: str, **read) -> list:
	"""A desk user's read of a DocType the pages only add to a line (a job's Task, a payment's Payment Entry), by their own
	rights. An empty list when they may not read the DocType at all, which `frappe.get_list` would refuse with an error
	for the whole page."""
	if not frappe.has_permission(doctype, "read"):
		return []

	return frappe.get_list(doctype, **read)


def refuse_invoice() -> None:
	frappe.throw(_("This invoice is not yours."), frappe.PermissionError)


def refuse_order() -> None:
	frappe.throw(_("This purchase order is not yours."), frappe.PermissionError)


def amount_of(row) -> float:
	"""The total the ERP shows: the rounded total unless the document turns rounding off."""
	return row.rounded_total if row.rounded_total and not row.disable_rounded_total else row.grand_total


def page_start(start) -> int:
	return max(cint(start), 0)


# Jobs


def job_orders(contractors: list[str], search: str | None) -> list[str]:
	"""The Purchase Orders of a contractor user's jobs that the Task search rule finds by `search` (`portal.matching`: the
	start of the job's number, serial no, claim or customer, or the customer's name). None are found when there is no
	search. A job the office took away is found only by the start of its number, which its row shows. A desk user's search
	does not come here: it is one condition of the list's own read (`desk_search`)."""
	text = (search or "").strip()
	if not text:
		return []

	offers = frappe.get_all(
		OFFER,
		filters={
			"party_type": SUPPLIER,
			"reference_doctype": TASK,
			"status": offer_flow.ACCEPTED,
			"purchase_order": ("is", "set"),
			"party": ("in", contractors),
		},
		fields=["reference_name", "purchase_order"],
	)
	tasks = list(dict.fromkeys(offer.reference_name for offer in offers))
	ours = frappe.get_all(
		TASK, filters={"name": ("in", tasks), "contractor": ("in", contractors)}, pluck="name"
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


def desk_order_search(text: str):
	"""The condition of a desk user's search of their orders: the start of the order's number, or its job. It goes into the
	list's own read (`records`), so the database finds, filters, checks the rights of and pages the orders in one query,
	however many jobs the text finds.

	A job is the Task that the order's accepted Assignment Offer points at, found by the Task search rule with the user's
	rights on Task, so a job they may not read finds nothing."""
	by_number = engine.number_condition(frappe.qb.DocType(PURCHASE_ORDER), text)
	by_job = engine.condition_of(PURCHASE_ORDER, text, ORDERS_BY_JOB)

	return by_number if by_job is None else by_number | by_job


def desk_invoice_search(text: str):
	"""The condition of a desk user's search of their invoices: the start of the invoice's number, or the job of an order it
	bills (`desk_order_search`)."""
	table = frappe.qb.DocType(PURCHASE_INVOICE)
	by_number = engine.number_condition(table, text)
	orders = engine.names_found(PURCHASE_ORDER, text, ORDERS_BY_JOB)
	if orders is None:
		return by_number

	lines = frappe.qb.DocType(PURCHASE_INVOICE_ITEM)
	invoices = frappe.get_all(
		PURCHASE_INVOICE_ITEM,
		filters=[lines["purchase_order"].isin(orders)],
		fields=["parent"],
		parent_doctype=PURCHASE_INVOICE,
		run=False,
	)

	return by_number | table["name"].isin(invoices)


def jobs_of(orders: list[str], contractors: list[str] | None) -> dict[str, dict]:
	"""The job of each Purchase Order that has one, by the order's name: the visit's number, the customer, the unit (its
	model) and the visit day. Only the jobs `contractors` accepted are found, and the customer is left out for a job the office
	took from the contractor. For a desk user (`contractors` is None) a job is found only when their rights let them read its
	Task."""
	orders = [order for order in orders if order]
	if not orders:
		return {}

	offer_filters = {
		"purchase_order": ("in", orders),
		"reference_doctype": TASK,
		"status": offer_flow.ACCEPTED,
	}
	if contractors is not None:
		offer_filters.update(party_type=SUPPLIER, party=("in", contractors))

	offers = frappe.get_all(
		OFFER,
		filters=offer_filters,
		fields=["purchase_order", "reference_name"],
		order_by="creation desc",
	)
	read_tasks = by_own_rights if contractors is None else frappe.get_all
	tasks = {
		task.name: task
		for task in read_tasks(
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

		ours = contractors is None or task.contractor in contractors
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
	"""The submitted Purchase Orders of the caller's Suppliers, the newest first, a page at a time: the orders the ERP
	still has to bill (`to_bill`: status To Receive and Bill or To Bill, so not Closed or On Hold) or fully billed
	(`billed`). `search` is the start of an order's number, or its job (`job_orders`)."""
	suppliers = listed_suppliers()
	if tab not in ORDER_TABS:
		frappe.throw(_("Unknown tab."), frappe.ValidationError)

	contractors = job_contractors()
	text = (search or "").strip()
	condition, or_filters = None, []
	if text and contractors is None:
		condition = desk_order_search(text)
	elif text:
		or_filters.append(engine.number_filter(PURCHASE_ORDER, text))
		by_job = job_orders(contractors, text)
		if by_job:
			or_filters.append([PURCHASE_ORDER, "name", "in", by_job])

	rows = records(
		PURCHASE_ORDER,
		suppliers,
		{"docstatus": SUBMITTED, **ORDER_TABS[tab]},
		condition=condition,
		or_filters=or_filters or None,
		fields=ORDER_FIELDS,
		order_by="transaction_date desc, creation desc",
		limit_start=page_start(start),
		limit_page_length=phone_visit.PAGE_SIZE + 1,
	)
	page = rows[: phone_visit.PAGE_SIZE]
	jobs = jobs_of([row.name for row in page], contractors)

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
	cancelled one, one that is not there and one that the ERP's own rule does not let the person read all get the same
	refusal."""
	suppliers = suppliers_of()
	found = frappe.db.get_value(PURCHASE_ORDER, name, ["supplier", "docstatus"], as_dict=True)
	if not found or found.docstatus != SUBMITTED or found.supplier not in suppliers:
		refuse_order()

	# The ERP's own rule for one document, asked on top of the Supplier check above.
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
		"job": jobs_of([name], job_contractors()).get(name),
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


def payment_entries(filters: dict, **read) -> list:
	"""The Payment Entries that pass `filters`. A desk user reads them by their own rights; anyone else reads them past their
	rights, so each caller asks only for the Payment Entries of invoices the person may read."""
	read_entries = by_own_rights if is_desk_user() else frappe.get_all

	return read_entries(PAYMENT_ENTRY, filters=filters, **read)


def payments_of(names: list[str], suppliers: list[str] | None) -> dict[str, list[dict]]:
	"""The submitted Payment Entries that pay the invoices of `names`, by the invoice's name: the payment's date,
	reference no. (the check no.) and total, and the part of it that pays this invoice. Only invoices the caller may read are
	looked at, whatever `names` holds, and a Journal Entry payment is not read."""
	if not names:
		return {}

	readable = records(
		PURCHASE_INVOICE, suppliers, {"name": ("in", names), "docstatus": SUBMITTED}, pluck="name"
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
	entries = {
		entry.name: entry
		for entry in payment_entries(filters, fields=["name", "posting_date", "reference_no", "paid_amount"])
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
	suppliers = listed_suppliers()
	if tab not in INVOICE_TABS:
		frappe.throw(_("Unknown tab."), frappe.ValidationError)

	contractors = job_contractors()
	text = (search or "").strip()
	condition, or_filters = None, []
	if text and contractors is None:
		condition = desk_invoice_search(text)
	elif text:
		or_filters.append(engine.number_filter(PURCHASE_INVOICE, text))
		by_orders = job_orders(contractors, text)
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

	rows = records(
		PURCHASE_INVOICE,
		suppliers,
		{"docstatus": SUBMITTED, **INVOICE_TABS[tab]},
		condition=condition,
		or_filters=or_filters or None,
		fields=INVOICE_FIELDS,
		order_by="posting_date desc, creation desc",
		limit_start=page_start(start),
		limit_page_length=phone_visit.PAGE_SIZE + 1,
	)
	page = rows[: phone_visit.PAGE_SIZE]

	names = [row.name for row in page]
	orders = orders_of_invoices(names)
	jobs = jobs_of([order for each in orders.values() for order in each], contractors)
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
	suppliers = listed_suppliers()
	day = getdate(today())
	owed = {"docstatus": SUBMITTED, "outstanding_amount": (">", 0)}

	return {
		"not_paid": owed_total(suppliers, owed),
		"overdue": owed_total(suppliers, {**owed, "due_date": ("<", day)}),
		"paid_last_30_days": paid_since(suppliers, day - timedelta(days=PAYMENT_DAYS)),
		"currency": frappe.db.get_default("currency"),
	}


def owed_total(suppliers: list[str] | None, filters: dict) -> float:
	"""What the invoices that pass `filters` still owe, added up by the database."""
	(row,) = records(
		PURCHASE_INVOICE, suppliers, filters, fields=[{"SUM": "outstanding_amount", "as": "owed"}]
	)

	return row.owed or 0


def paid_since(suppliers: list[str] | None, since) -> float:
	"""The parts of the submitted Payment Entries dated `since` or later that pay an invoice the caller may read. The entries
	are found by their date first, so the read does not grow with the caller's invoices. A Supplier user's are the entries
	that pay their Suppliers."""
	filters = {"docstatus": SUBMITTED, "payment_type": "Pay", "posting_date": (">=", since)}
	if suppliers is not None:
		filters.update(party_type=SUPPLIER, party=("in", suppliers))

	entries = payment_entries(filters, pluck="name")
	if not entries:
		return 0

	references = frappe.get_all(
		PAYMENT_ENTRY_REFERENCE,
		filters={"parent": ("in", entries), "reference_doctype": PURCHASE_INVOICE},
		fields=["reference_name", "allocated_amount"],
		parent_doctype=PAYMENT_ENTRY,
	)
	invoices = list(dict.fromkeys(reference.reference_name for reference in references))
	readable = set(
		records(PURCHASE_INVOICE, suppliers, {"name": ("in", invoices), "docstatus": SUBMITTED}, pluck="name")
	)

	return sum(reference.allocated_amount for reference in references if reference.reference_name in readable)


@frappe.whitelist()
def get_invoice(name: str) -> dict:
	"""One invoice, for its page: the lines, the job and the payments. Another company's invoice, a draft, a cancelled one,
	one that is not there and one that the ERP's own rule does not let the person read all get the same
	refusal."""
	suppliers = suppliers_of()
	found = frappe.db.get_value(PURCHASE_INVOICE, name, ["supplier", "docstatus"], as_dict=True)
	if not found or found.docstatus != SUBMITTED or found.supplier not in suppliers:
		refuse_invoice()

	# The ERP's own rule for one document, asked on top of the Supplier check above.
	doc = frappe.get_doc(PURCHASE_INVOICE, name)
	if not frappe.has_website_permission(doc):
		refuse_invoice()

	orders = orders_of_invoices([name]).get(name, [])
	jobs = jobs_of(orders, job_contractors())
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


def also_paid(name: str, payments: list[dict], suppliers: list[str] | None) -> list[dict]:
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
			records(
				PURCHASE_INVOICE,
				suppliers,
				{
					"name": ("in", [reference.reference_name for reference in references]),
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

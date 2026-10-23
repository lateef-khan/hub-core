# License: MIT
"""Reads and writes the lines of an RMA.

Another document's hook (`events.py`) or a button (`actions.py`) tells a line what happened to its unit: it came
in, a credit note was made, the replacement went out. The line is written with `frappe.db.set_value`, as
ERPNext does for the progress fields of an order, so a submitted RMA changes without being saved again. The
RMA's `modified` moves with it, so a form that was open before shows the "document has been modified" notice
instead of saving old values over the new ones.
"""

import frappe

from hub_erp.service import claims
from hub_erp.service.rma import rule

SOURCES = ("Delivery Note", "Sales Invoice")
RMA = "RMA"
RMA_ITEM = "RMA Item"
RMA_TYPE = "RMA Type"
WARRANTY_CLAIM = "Warranty Claim"


def type_values(rma_type: str):
	"""The RMA Type fields the code acts on."""
	return frappe.get_cached_value(
		RMA_TYPE, rma_type, ["outcome", "receive_unit", "receipt_warehouse", "disabled"], as_dict=True
	)


def view(row) -> frappe._dict:
	"""A line as `rule.py` reads it: the type's outcome and the progress the line has made."""
	kind = type_values(row.rma_type)
	claim_closed = bool(row.warranty_claim) and (
		frappe.db.get_value(WARRANTY_CLAIM, row.warranty_claim, "status") == "Closed"
	)
	return frappe._dict(
		outcome=kind.outcome,
		receive_unit=kind.receive_unit,
		received_on=row.received_on,
		credit_note=row.credit_note,
		returned_on=row.returned_on,
		warranty_claim_closed=claim_closed,
	)


def status_for(doc) -> str:
	return rule.status_of(doc.docstatus, [view(row) for row in doc.get("items")])


def is_live(doctype: str | None, name: str | None) -> bool:
	"""A document a line points at that was made and not cancelled or deleted. A line with none can make it."""
	return bool(doctype and name) and frappe.db.get_value(doctype, name, "docstatus") in (0, 1)


def lines_where(**filters) -> list:
	"""The lines of authorized RMAs that match, each with its `name` and its RMA in `parent`."""
	return frappe.get_all(
		RMA_ITEM,
		filters={**filters, "parenttype": RMA, "docstatus": 1},
		fields=[
			"name",
			"parent",
			"serial_no",
			"item_code",
			"qty",
			"rma_type",
			"warranty_claim",
			"sales_order_item",
		],
		parent_doctype=RMA,
		order_by="idx asc",
	)


def record(line, values: dict, note: str) -> None:
	"""Writes `values` on the line and works out the RMA's status again. `note` goes on the RMA's timeline."""
	frappe.db.set_value(RMA_ITEM, line.name, values)
	refresh(line.parent, note)


def refresh(rma_name: str, note: str | None = None) -> None:
	"""Works out the status of the RMA from its lines and saves it when it changed. An RMA that has just become
	Completed may resolve its Issue (`claims.resolve_issue_of_rma`)."""
	doc = frappe.get_doc(RMA, rma_name)
	status = status_for(doc)
	frappe.db.set_value(RMA, rma_name, "status", status)
	if note:
		doc.add_comment("Info", note)
	if status == rule.COMPLETED and doc.status != rule.COMPLETED:
		claims.resolve_issue_of_rma(rma_name)


def outcome_of(line) -> str:
	return type_values(line.rma_type).outcome


def sale_of(serial_no: str) -> tuple[str, str] | None:
	"""The Delivery Note or Sales Invoice that last took the unit out of stock to a customer, from the unit's
	bundles. None: the unit has not been sold (or was sold before bundles)."""
	bundle, entry = frappe.qb.DocType("Serial and Batch Bundle"), frappe.qb.DocType("Serial and Batch Entry")
	found = (
		frappe.qb.from_(entry)
		.join(bundle)
		.on(bundle.name == entry.parent)
		.select(bundle.voucher_type, bundle.voucher_no)
		.where(
			(entry.serial_no == serial_no)
			& (bundle.docstatus == 1)
			& (bundle.is_cancelled == 0)
			& (bundle.type_of_transaction == "Outward")
			& (bundle.voucher_type.isin(SOURCES))
		)
		.orderby(bundle.creation, order=frappe.qb.desc)
		.limit(1)
		.run()
	)
	return tuple(found[0]) if found else None

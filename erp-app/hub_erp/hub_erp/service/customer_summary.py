# License: MIT
"""What a service agent needs to know about a customer, in one call: `get(customer)`.

The serial picker of the Issue form (`public/js/serial_picker.js`) lists the units from it, and the summary at the top of the Customer form
reads the contact and units with the same functions (`contact_of`, `units_of`), so the coverage of a unit has one source.

Every part is read with the caller's own rights (`frappe.get_list`, `has_permission`). A part the caller may not
read is left out and named in `hidden`, so a screen can say so instead of showing a wrong zero. Coverage comes from
`coverage.resolve_many`, one set of queries for all units, not one for each.

A caller who reads none of Customer, Issue, Warranty Claim and Serial No is refused.

The lists are short on purpose: the open ones (up to `OPEN_LIMIT`) and a few of the latest finished Issues
(`RECENT_LIMIT`). The full lists are the Connections of the Customer. The Customer form's summary does not read them: it
counts (`count_of`) and reads a page at a time (`customer_360.py`), using `check_customer`, `contact_of` and `units_of` from here.
"""

import re

import frappe
from frappe import _

from hub_erp.service import coverage

CUSTOMER = "Customer"
SERIAL_NO = "Serial No"
CONTACT = "Contact"
ADDRESS = "Address"
ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
RMA = "RMA"
TASK = "Task"

UNIT_LIMIT = 500
OPEN_LIMIT = 20
RECENT_LIMIT = 5

ISSUE_DONE = ("Resolved", "Closed")
CLAIM_DONE = ("Closed", "Cancelled")
RMA_DONE = ("Completed", "Cancelled")
TASK_DONE = ("Completed", "Cancelled")


@frappe.whitelist()
def get(customer: str) -> dict:
	"""The customer's contact, units with their coverage, cases, claims, returns and visits.

	Returns `customer`, `units`, `issues`, `claims`, `rmas`, `visits` and `hidden`. Each unit has `components`,
	a row for each component its coverage names (`coverage.component_rows`, from `coverage.resolve_many`). A list is empty, and named in `hidden`, when the caller may not read that DocType.
	"""
	return summary_of(customer)


def check_customer(customer: str) -> None:
	"""Refuses a caller who reads none of Customer, Issue, Warranty Claim and Serial No, and a customer that does not exist."""
	if not any(
		frappe.has_permission(doctype, "read") for doctype in (CUSTOMER, ISSUE, WARRANTY_CLAIM, SERIAL_NO)
	):
		frappe.throw(
			_(
				"You need to read Customers, Issues, Warranty Claims or Serial Nos to see a customer's summary."
			),
			frappe.PermissionError,
		)
	if not frappe.db.exists(CUSTOMER, customer):
		frappe.throw(_("Customer {0} does not exist.").format(customer), frappe.DoesNotExistError)


def count_of(doctype: str, filters: dict) -> int:
	"""How many records of `doctype` the caller may read that match `filters`, counted by the database."""
	rows = frappe.get_list(doctype, filters=filters, fields=[{"COUNT": "name", "as": "total"}], limit=0)
	return rows[0].total if rows else 0


def summary_of(customer: str, open_limit: int = OPEN_LIMIT) -> dict:
	"""`get` with up to `open_limit` open records of each kind; 0 reads them all."""
	check_customer(customer)
	hidden = []
	summary = {"customer": contact_of(customer, hidden)}
	summary["units"] = units_of(customer, hidden)
	summary["issues"] = issues_of(customer, hidden, open_limit)
	summary["claims"] = open_of(
		WARRANTY_CLAIM, customer, CLAIM_DONE, ["name", "status", "serial_no", "issue"], hidden, open_limit
	)
	summary["rmas"] = open_of(RMA, customer, RMA_DONE, ["name", "status", "issue"], hidden, open_limit)
	summary["visits"] = visits_of(customer, hidden, open_limit)
	summary["hidden"] = hidden
	return summary


def contact_of(customer: str, hidden: list[str]) -> dict:
	"""The customer's name, phone, email and address as the ERP keeps them on the Customer. A site where the
	Customer's own copies are empty (they are filled when the Customer form is saved) gets them from the primary
	Contact and Address, when the caller may read those."""
	if not frappe.has_permission(CUSTOMER, "read", doc=customer):
		hidden.append(CUSTOMER)
		return {"name": customer}
	row = frappe.db.get_value(
		CUSTOMER,
		customer,
		[
			"customer_name",
			"mobile_no",
			"email_id",
			"primary_address",
			"territory",
			"customer_primary_contact",
			"customer_primary_address",
		],
		as_dict=True,
	)
	phone, email, address = row.mobile_no, row.email_id, one_line(row.primary_address)
	if not (phone and email) and row.customer_primary_contact and frappe.has_permission(CONTACT, "read"):
		person = frappe.db.get_value(
			CONTACT, row.customer_primary_contact, ["mobile_no", "phone", "email_id"], as_dict=True
		)
		if person:
			phone = phone or person.mobile_no or person.phone
			email = email or person.email_id
	if not address and row.customer_primary_address and frappe.has_permission(ADDRESS, "read"):
		address = address_line(row.customer_primary_address)
	return {
		"name": customer,
		"customer_name": row.customer_name,
		"phone": phone,
		"email": email,
		"address": address,
		"territory": row.territory,
	}


def one_line(address: str | None) -> str | None:
	"""The ERP keeps the Customer's `primary_address` as HTML, one line of the address to each `<br>`."""
	return re.sub(r"\s*<br\s*/?>\s*", ", ", address).strip(", ") or None if address else None


def address_line(name: str) -> str | None:
	"""An Address on one line: "418 Barton Springs Rd, Austin, TX 78704"."""
	row = frappe.db.get_value(
		ADDRESS, name, ["address_line1", "address_line2", "city", "state", "pincode"], as_dict=True
	)
	if not row:
		return None
	region = " ".join(part for part in (row.state, row.pincode) if part)
	return (
		", ".join(part for part in (row.address_line1, row.address_line2, row.city, region) if part) or None
	)


def units_of(customer: str, hidden: list[str], limit: int = UNIT_LIMIT, start: int = 0) -> list[dict]:
	"""`limit` of the units that belong to the customer from the `start`-th on (Item Code, then Serial No), each with what
	its coverage says today."""
	if not frappe.has_permission(SERIAL_NO, "read"):
		hidden.append(SERIAL_NO)
		return []
	rows = frappe.get_list(
		SERIAL_NO,
		filters={"customer": customer},
		fields=["name", "item_code", "item_name", "installed_at", "installation_date"],
		order_by="item_code asc, name asc",
		start=start,
		page_length=limit,
	)
	answers = coverage.resolve_many([row.name for row in rows])
	units = []
	for row in rows:
		answer = answers[row.name]
		units.append(
			{
				"serial_no": row.name,
				"item_code": row.item_code,
				"item_name": row.item_name,
				"installed_at": row.installed_at,
				"installation_date": row.installation_date,
				"components": coverage.component_rows(answer.components),
			}
		)
	return units


def issues_of(customer: str, hidden: list[str], open_limit: int = OPEN_LIMIT) -> list[dict]:
	"""Every open Issue (up to `open_limit`), then the latest `RECENT_LIMIT` finished ones. `open` says which."""
	if not frappe.has_permission(ISSUE, "read"):
		hidden.append(ISSUE)
		return []
	fields = ["name", "subject", "status", "serial_no", "opening_date", "modified"]
	issues = frappe.get_list(
		ISSUE,
		filters={"customer": customer, "status": ("not in", ISSUE_DONE)},
		fields=fields,
		order_by="modified desc",
		limit=open_limit,
	)
	recent = frappe.get_list(
		ISSUE,
		filters={"customer": customer, "status": ("in", ISSUE_DONE)},
		fields=fields,
		order_by="modified desc",
		limit=RECENT_LIMIT,
	)
	return [{**row, "open": True} for row in issues] + [{**row, "open": False} for row in recent]


def open_of(
	doctype: str,
	customer: str,
	done: tuple[str, ...],
	fields: list[str],
	hidden: list[str],
	open_limit: int = OPEN_LIMIT,
) -> list[dict]:
	"""The customer's records of `doctype` that are not in a `done` status."""
	if not frappe.has_permission(doctype, "read"):
		hidden.append(doctype)
		return []
	return frappe.get_list(
		doctype,
		filters={"customer": customer, "status": ("not in", done)},
		fields=fields,
		order_by="modified desc",
		limit=open_limit,
	)


def visits_of(customer: str, hidden: list[str], open_limit: int = OPEN_LIMIT) -> list[dict]:
	"""The customer's open visits: Tasks that serve a Warranty Claim."""
	if not frappe.has_permission(TASK, "read"):
		hidden.append(TASK)
		return []
	return frappe.get_list(
		TASK,
		filters={"customer": customer, "warranty_claim": ("is", "set"), "status": ("not in", TASK_DONE)},
		fields=["name", "subject", "status", "exp_start_date", "serial_no", "warranty_claim"],
		order_by="exp_start_date asc, modified desc",
		limit=open_limit,
	)


def iso(day) -> str | None:
	return day.isoformat() if day else None

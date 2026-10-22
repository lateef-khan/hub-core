# License: MIT
"""The "Service" group in the Connections of Customer and Serial No: the unit's cases, claims, visits, coverage and
returns on its page, and the customer's units, returns, visits and coverage on theirs.

They are Frappe's Document Links, the rows that Customize Form's Connections tab writes. A link that is missing is
added on every install and migrate, and one that is there is left as it is.
"""

from typing import NamedTuple

import frappe

GROUP = "Service"
CUSTOMER = "Customer"
SERIAL_NO = "Serial No"
DOC_TYPE_LINK = "DocType Link"


class Connection(NamedTuple):
	"""A document that links to the DocType: `link_doctype` has the field `link_fieldname` that holds the link. A
	line of a table (`table_fieldname` of `parent_doctype`) is reached through its parent."""

	link_doctype: str
	link_fieldname: str
	parent_doctype: str | None = None
	table_fieldname: str | None = None


CONNECTIONS: dict[str, tuple[Connection, ...]] = {
	CUSTOMER: (
		Connection(SERIAL_NO, "customer"),
		Connection("RMA", "customer"),
		Connection("Task", "customer"),
		Connection("Warranty Coverage", "customer"),
	),
	SERIAL_NO: (
		Connection("Issue", "serial_no"),
		Connection("Warranty Claim", "serial_no"),
		Connection("Task", "serial_no"),
		Connection("Warranty Coverage", "serial_no"),
		Connection("RMA Item", "serial_no", parent_doctype="RMA", table_fieldname="items"),
	),
}


def apply_document_links() -> list[str]:
	"""Adds each missing link. Returns "<DocType>: <linked DocType>" for each one it added."""
	added = []
	for doctype, connections in CONNECTIONS.items():
		missing = [c for c in connections if not has_link(doctype, c)]
		if missing:
			add_links(doctype, missing)
			added += [f"{doctype}: {c.link_doctype}" for c in missing]
	return added


def has_link(doctype: str, connection: Connection) -> bool:
	return bool(
		frappe.db.exists(
			DOC_TYPE_LINK,
			{
				"parent": doctype,
				"link_doctype": connection.link_doctype,
				"link_fieldname": connection.link_fieldname,
			},
		)
	)


def add_links(doctype: str, connections: list[Connection]) -> None:
	"""Adds the links through Customize Form, as a person does, so Frappe writes the rows and clears its caches."""
	form = frappe.get_doc("Customize Form")
	form.doc_type = doctype
	form.fetch_to_customize()
	for connection in connections:
		form.append("links", {**row(connection), "custom": 1, "group": GROUP})
	form.save_customization()


def row(connection: Connection) -> dict:
	values = {"link_doctype": connection.link_doctype, "link_fieldname": connection.link_fieldname}
	if connection.table_fieldname:
		values |= {
			"is_child_table": 1,
			"parent_doctype": connection.parent_doctype,
			"table_fieldname": connection.table_fieldname,
		}
	return values

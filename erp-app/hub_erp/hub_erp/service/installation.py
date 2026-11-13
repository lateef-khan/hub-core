# License: MIT
"""Where and when a unit was installed, from its Installation Note.

ERPNext's Installation Note records the day and the address a delivered unit was set up, and nothing reads it
back. On submit, each unit in its items gets `installed_at` (the note's address), `installation_date` and
`installation_note` (the note) on its Serial No (`custom_fields.py`). So the installed base of a customer is a
list of Serial Nos (`report/installed_base/`).

- A unit installed again keeps the later installation date: a note older than the unit's record does not
  replace it.
- Cancelling the note that made the record puts back the latest other submitted note of the unit for its
  customer, by the same rule, and clears the record when there is none.
- A unit that leaves the customer the note was for (back in a warehouse, or delivered to another customer) loses
  the record, since it is no longer installed there (`forget_if_moved`, called after each stock movement).
- A record typed by hand has no `installation_note`, and this code leaves it alone.
"""

from datetime import date

import frappe
from erpnext.stock.utils import get_valid_serial_nos
from frappe.utils import getdate

from hub_erp.shared.like import like_contains

SERIAL_NO = "Serial No"
INSTALLATION_NOTE = "Installation Note"
EMPTY = {"installed_at": None, "installation_date": None, "installation_note": None}


def replaces(current: date | str | None, new: date | str) -> bool:
	"""True when an installation on `new` takes the place of the unit's record of `current`."""
	return not current or getdate(new) >= getdate(current)


def on_installation_note_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Installation Note."""
	for item in doc.items:
		for serial_no in get_valid_serial_nos(item.serial_no):
			current = frappe.db.get_value(SERIAL_NO, serial_no, "installation_date")
			if not replaces(current, doc.inst_date):
				continue
			values = {"installation_date": doc.inst_date, "installation_note": doc.name}
			if doc.customer_address:
				values["installed_at"] = doc.customer_address
			frappe.db.set_value(SERIAL_NO, serial_no, values)


def on_installation_note_cancel(doc, method=None) -> None:
	"""The `on_cancel` hook of Installation Note: the units it made the record of get the record of their latest
	other submitted note for their customer, or lose it when there is none. A note with no address leaves the
	address as it is, as on submit."""
	for serial_no in frappe.get_all(SERIAL_NO, filters={"installation_note": doc.name}, pluck="name"):
		customer = frappe.db.get_value(SERIAL_NO, serial_no, "customer")
		latest = latest_note(serial_no, doc.name, customer)
		values = dict(EMPTY)
		if latest:
			values = {"installation_date": latest.inst_date, "installation_note": latest.name}
			if latest.customer_address:
				values["installed_at"] = latest.customer_address
		frappe.db.set_value(SERIAL_NO, serial_no, values)
		forget_if_moved(serial_no)


def latest_note(serial_no: str, cancelled: str, customer: str | None):
	"""The submitted Installation Note of the unit for `customer`, other than `cancelled`, that `replaces` keeps,
	or None."""
	rows = frappe.get_all(
		"Installation Note Item",
		filters={
			"serial_no": ["like", like_contains(serial_no)],
			"docstatus": 1,
			"parent": ["!=", cancelled],
		},
		fields=["parent", "serial_no"],
	)
	names = sorted({row.parent for row in rows if serial_no in get_valid_serial_nos(row.serial_no)})
	if not names:
		return None
	latest = None
	for note in frappe.get_all(
		INSTALLATION_NOTE,
		filters={"name": ["in", names], "customer": customer},
		fields=["name", "inst_date", "customer_address"],
		order_by="creation asc",
	):
		if latest is None or replaces(latest.inst_date, note.inst_date):
			latest = note
	return latest


def forget_if_moved(serial_no: str) -> None:
	"""Clears the unit's installation record when the unit is back in a warehouse, or is another customer's.

	A unit that is back in stock still names its customer at this point (ERPNext erases the customer a moment
	later), so the warehouse is what says it left."""
	unit = frappe.db.get_value(
		SERIAL_NO, serial_no, ["customer", "warehouse", "installation_note"], as_dict=True
	)
	if not unit or not unit.installation_note:
		return
	if (
		unit.warehouse
		or frappe.db.get_value(INSTALLATION_NOTE, unit.installation_note, "customer") != unit.customer
	):
		frappe.db.set_value(SERIAL_NO, serial_no, EMPTY)

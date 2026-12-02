# License: MIT
"""A second owner: a support user moves a registered unit to its new owner, or voids its warranty.

Both are deliberate actions with a reason, called from the buttons of the Serial No form
(`public/js/serial_warranty.js`). The reason is kept where the ERP keeps such things: the voided coverage's Void Reason,
and a Comment on the Serial No.

- `transfer_unit` makes the unit the new owner's. The warranty follows the unit and keeps its dates
  (`coverage.transfer`). A unit that has no warranty left (it was voided, or it never had one) just changes owner.
- `void_warranty` voids every coverage of the unit (`coverage.void_serial`). The unit stays its owner's.
"""

import frappe
from frappe import _

from hub_erp.service import coverage, installation

SERIAL_NO = "Serial No"
WARRANTY_COVERAGE = "Warranty Coverage"
CUSTOMER = "Customer"


@frappe.whitelist()
def transfer_unit(serial_no: str, to_customer: str, reason: str) -> dict:
	"""Makes `to_customer` the owner of `serial_no`, and the unit's coverage theirs with the same dates.
	Returns `serial_no`, `customer` and `coverages` (the names of the new coverages)."""
	reason = _reason(reason)
	unit = _unit(serial_no)
	frappe.has_permission(WARRANTY_COVERAGE, "create", throw=True)
	if not frappe.db.exists(CUSTOMER, to_customer):
		frappe.throw(_("Customer {0} does not exist.").format(to_customer), frappe.DoesNotExistError)
	if not unit.customer:
		frappe.throw(_("{0} has no owner. Register it for the new owner instead.").format(serial_no))
	if unit.warehouse:
		frappe.throw(_("{0} is still in stock. Check the number.").format(serial_no))
	if unit.customer == to_customer:
		frappe.throw(_("{0} belongs to {1} already.").format(serial_no, to_customer))
	previous = unit.customer
	coverages = coverage.transfer(serial_no, to_customer, reason)
	# The coverages restamp the unit's customer; a unit with no coverage left is moved by hand.
	unit = frappe.get_doc(SERIAL_NO, serial_no)
	if unit.customer != to_customer:
		unit.customer = to_customer
		unit.save()
	installation.forget_if_moved(serial_no)
	unit.add_comment("Info", _("Moved from {0} to {1}. {2}").format(previous, to_customer, reason))
	return {"serial_no": serial_no, "customer": to_customer, "coverages": coverages}


@frappe.whitelist()
def void_warranty(serial_no: str, reason: str) -> dict:
	"""Voids every coverage of `serial_no`: its warranty is disabled. Returns `serial_no` and `voided` (their names)."""
	reason = _reason(reason)
	unit = _unit(serial_no)
	if not frappe.db.exists(WARRANTY_COVERAGE, {"serial_no": serial_no, "docstatus": 1}):
		frappe.throw(_("{0} has no warranty to void.").format(serial_no))
	voided = coverage.void_serial(serial_no, reason)
	unit.add_comment("Info", _("Warranty voided. {0}").format(reason))
	return {"serial_no": serial_no, "voided": voided}


def _reason(reason: str | None) -> str:
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Give a reason."))
	return reason


def _unit(serial_no: str):
	"""The Serial No, when the user may change it and cancel its coverage."""
	unit = frappe.get_doc(SERIAL_NO, serial_no)
	unit.check_permission("write")
	frappe.has_permission(WARRANTY_COVERAGE, "cancel", throw=True)
	return unit

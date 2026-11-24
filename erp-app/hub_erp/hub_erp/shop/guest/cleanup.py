# License: MIT
"""The daily clean-up of shoppers who never ordered.

Every guest who adds to the cart gets a User, a Customer, a Contact and a draft Quotation (`shopper.py`). Most of them
leave. A shopper is deleted, with those records, when it is older than STALE_DAYS, its cart has not changed in that
time, and it has no order, no submitted Quotation and no Payment Request. This job never deletes a shopper that has
ordered: its Customer owns the order. The fold (`fold.py`) signs such a shopper out and deletes its User when it
merges the shopper's Customer with another guest Customer of the same email.
"""

import frappe
from frappe.utils import add_days, now_datetime

from hub_erp.shop.guest.shopper import SHOPPER_DOMAIN, shopper_customer

STALE_DAYS = 7
BATCH = 200


def delete_stale_shoppers(days: int = STALE_DAYS, limit: int = BATCH) -> list[str]:
	"""The `daily` scheduler job. Returns the shoppers it deleted."""
	cutoff = add_days(now_datetime(), -days)
	deleted = []
	# The shoppers kept so far stay ahead in the order, so the next page starts after them.
	kept = 0
	while len(deleted) < limit:
		users = frappe.get_all(
			"User",
			filters={"name": ["like", f"%@{SHOPPER_DOMAIN}"], "creation": ["<", cutoff]},
			pluck="name",
			order_by="creation asc, name asc",
			limit_start=kept,
			limit=limit,
		)
		if not users:
			break
		for user in users:
			if len(deleted) == limit:
				break
			if delete_if_stale(user, cutoff):
				deleted.append(user)
			else:
				kept += 1
	return deleted


def delete_if_stale(user: str, cutoff) -> bool:
	"""Deletes the shopper when it is unused. True when it was deleted."""
	customer = shopper_customer(user)
	if customer and not is_unused(customer, cutoff):
		return False
	try:
		delete_shopper(user, customer)
		frappe.db.commit()
		return True
	except Exception:  # noqa: BLE001 - one shopper that cannot be deleted must not stop the others
		frappe.db.rollback()
		frappe.log_error(title=f"Guest shopper {user} could not be deleted", message=frappe.get_traceback())
		return False


def is_unused(customer: str, cutoff) -> bool:
	"""True when the Customer never ordered and its cart has been still since the cutoff."""
	if frappe.db.exists("Sales Order", {"customer": customer}):
		return False
	if frappe.db.exists("Quotation", {"party_name": customer, "docstatus": ["!=", 0]}):
		return False
	if frappe.db.exists("Payment Request", {"party": customer}):
		return False
	return not frappe.db.exists("Quotation", {"party_name": customer, "modified": [">", cutoff]})


def delete_shopper(user: str, customer: str | None) -> None:
	if customer:
		for quotation in frappe.get_all("Quotation", filters={"party_name": customer}, pluck="name"):
			frappe.delete_doc("Quotation", quotation, ignore_permissions=True, force=True)
		links = frappe.get_all(
			"Dynamic Link",
			filters={
				"link_doctype": "Customer",
				"link_name": customer,
				"parenttype": ["in", ["Address", "Contact"]],
			},
			fields=["parent", "parenttype"],
		)
		for link in links:
			frappe.delete_doc(link.parenttype, link.parent, ignore_permissions=True, force=True)
		frappe.delete_doc("Customer", customer, ignore_permissions=True, force=True)
	frappe.delete_doc("User", user, ignore_permissions=True, force=True)

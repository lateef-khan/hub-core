# License: MIT
"""The dealer group of Support Settings: a dealer is a Customer in it, or in a group under it.

ERPNext keeps a dealer that buys from the company as a Customer, in a Customer Group (its Sales Partner is a
commission record). The group is the company's to change; the first one is made once (`seeds.py`).
"""

import frappe

SUPPORT_SETTINGS = "Support Settings"
CUSTOMER_GROUP = "Customer Group"
CUSTOMER = "Customer"

GROUP = "dealer_group"


def dealer_group() -> str:
	"""The Customer Group of the dealers, or empty when the company named none."""
	return frappe.db.get_single_value(SUPPORT_SETTINGS, GROUP) or ""


def groups_under(group: str) -> list[str]:
	"""The group and every group under it."""
	lft, rgt = frappe.db.get_value(CUSTOMER_GROUP, group, ["lft", "rgt"]) or (None, None)
	if lft is None:
		return [group]
	return frappe.get_all(CUSTOMER_GROUP, filters={"lft": [">=", lft], "rgt": ["<=", rgt]}, pluck="name")


def is_dealer_group(group: str | None) -> bool:
	"""Whether a Customer of `group` is a dealer."""
	dealers = dealer_group()
	return bool(group and dealers and group in groups_under(dealers))


def is_dealer(customer: str | None) -> bool:
	"""Whether the Customer is a dealer: it is in the dealer group, or in a group under it."""
	return bool(customer) and is_dealer_group(frappe.db.get_value(CUSTOMER, customer, "customer_group"))

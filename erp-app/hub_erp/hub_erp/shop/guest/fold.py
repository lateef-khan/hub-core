# License: MIT
"""The daily fold: one guest Customer per email.

Each guest checkout makes its own Customer (`shopper.py`), so a guest who orders twice has two. This job merges
("folds") each newer guest Customer of an email into the oldest one, so the staff see one history for the email and
a sign-in with the email finds it all. A guest Customer is the one `guest_customer.py` defines; with no Guest Customer
Group set, no Customer is one and nothing is folded. A Customer of an account (a dealer, or a guest Customer that the
staff moved out of the group, disabled or gave a price list) is never folded and never folded into: staff merge one
by hand in Desk ("Merge with existing") when they judge it right.

The merge is the framework's own (`rename_doc` with `merge`, as Desk's "Merge with existing" runs it on the long queue). It
moves the orders, payments, ledger rows, Addresses and Contacts of the newer Customer to the oldest and deletes the
newer one. It changes no amount or rate, so a guest's prices stay as they were.

A fold waits until neither Customer has an order from the last day, so the guest's payment in the checkout session is
never touched. Only Customers with an order take part: a Customer whose guest typed the details and left is
`cleanup.py`'s. Before the merge, the shoppers of both Customers are signed out: a shopper still signed in would
otherwise become a Portal User of the oldest Customer and read every order of the email. After the merge the
shoppers are deleted. Their Contacts stay, linked to the oldest Customer, as the contact person of their orders. The
guest keeps the signed order link (`order_link.py`), which needs no shopper.

Each fold runs in a savepoint and is committed on its own. One that fails is undone, logged, and left for the next
run; its order stays valid on its own Customer. A run folds at most BATCH, as the clean-up does, so an existing site's
old duplicates are folded a batch a day.
"""

import frappe
from frappe.model.rename_doc import rename_doc
from frappe.sessions import clear_sessions
from frappe.utils import add_days, now_datetime

from hub_erp.shop.guest.custom_fields import GUEST_EMAIL
from hub_erp.shop.guest.guest_customer import guest_customer_filters
from hub_erp.shop.guest.settings import guest_customer_group
from hub_erp.shop.guest.shopper import SHOPPER_DOMAIN

WAIT_DAYS = 1
BATCH = 200
SAVEPOINT = "hub_erp_guest_fold"


def fold_guest_customers(limit: int = BATCH) -> list[tuple[str, str]]:
	"""The `daily_long` scheduler job. Returns each fold it made as (folded Customer, oldest Customer)."""
	group = guest_customer_group()
	if not group:
		return []

	cutoff = add_days(now_datetime(), -WAIT_DAYS)
	folded = []
	for customer, oldest in due_folds(group, cutoff):
		if len(folded) == limit:
			break

		if fold(customer, oldest):
			folded.append((customer, oldest))

	return folded


def due_folds(group: str, cutoff):
	"""(newer guest Customer, oldest guest Customer) of each email, for the Customers whose orders are all older
	than the cutoff. An email whose oldest Customer has an order since the cutoff waits whole."""
	for customers in guest_customers_by_email(group).values():
		if len(customers) < 2:
			continue

		ordered = [
			customer for customer in customers if frappe.db.exists("Sales Order", {"customer": customer})
		]
		if len(ordered) < 2 or not settled(ordered[0], cutoff):
			continue

		for customer in ordered[1:]:
			if settled(customer, cutoff):
				yield customer, ordered[0]


def guest_customers_by_email(group: str) -> dict[str, list[str]]:
	"""The guest Customers of each email, oldest first."""
	rows = frappe.get_all(
		"Customer",
		filters=guest_customer_filters(group),
		fields=["name", GUEST_EMAIL],
		order_by="creation asc, name asc",
	)
	by_email = {}
	for row in rows:
		by_email.setdefault(row[GUEST_EMAIL].lower(), []).append(row["name"])

	return by_email


def settled(customer: str, cutoff) -> bool:
	"""True when the Customer has no order from after the cutoff."""
	return not frappe.db.exists("Sales Order", {"customer": customer, "creation": [">", cutoff]})


def shoppers_of(customer: str) -> list[str]:
	return frappe.get_all(
		"Portal User",
		filters={"parenttype": "Customer", "parent": customer, "user": ["like", f"%@{SHOPPER_DOMAIN}"]},
		pluck="user",
	)


def fold(customer: str, oldest: str) -> bool:
	"""Merges the Customer into the oldest guest Customer of its email. True when it was folded."""
	oldest_shoppers = shoppers_of(oldest)
	shoppers = shoppers_of(customer) + oldest_shoppers
	# The framework commits each sign-out, so it comes before the savepoint. A shopper signed out of a fold that fails
	# has only lost a session more than a day old; its order and link stand.
	for shopper in shoppers:
		clear_sessions(shopper, force=True)

	frappe.db.savepoint(SAVEPOINT)
	try:
		rename_doc(
			"Customer",
			customer,
			oldest,
			merge=True,
			ignore_permissions=True,
			show_alert=False,
			rebuild_search=False,
		)
		for shopper in shoppers:
			frappe.delete_doc("User", shopper, ignore_permissions=True, force=True)

		# The merge deleted the newer Customer's Portal Users; the oldest one's shopper rows go with their Users.
		if oldest_shoppers:
			frappe.db.delete(
				"Portal User", {"parenttype": "Customer", "parent": oldest, "user": ["in", oldest_shoppers]}
			)
	except Exception:  # noqa: BLE001 - one fold that fails must not stop the others
		# Read the traceback first: the rollback below may raise and replace it.
		traceback = frappe.get_traceback()
		try:
			frappe.db.rollback(save_point=SAVEPOINT)
		except Exception:  # noqa: BLE001 - a deadlock already rolled back the whole transaction, savepoint included
			frappe.db.rollback()
		frappe.log_error(
			title=f"Guest Customer {customer} could not be folded into {oldest}",
			message=traceback,
		)
		return False

	frappe.db.commit()
	return True

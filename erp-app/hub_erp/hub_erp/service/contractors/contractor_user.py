# License: MIT
"""Who a contractor user is, and the check every contractor call makes first.

A contractor user is a website user whom the office added to the Portal Users of a Supplier that is a contractor: a
Supplier in the Supplier Group of Support Settings (or in a group under it) that is not disabled. Nothing else makes
one, so the office alone gives and takes away the access, with the Supplier form's own rights.

The answer is read from the database on every call and kept nowhere, so disabling the Supplier, moving it out of the
group or removing the Portal User ends the access at the person's next request.
"""

import frappe
from frappe import _

from hub_erp.service.contractors import explorer, settings

SUPPLIER = "Supplier"
PORTAL_USER = "Portal User"
USER = "User"
DESK_USER = "System User"
GUEST = "Guest"
FIELD_SERVICE = "field-service"


def contractors_of(user: str | None = None) -> list[str]:
	"""The contractors the person works for, by name. Empty for a guest, a desk user, and a person who is on no contractor's
	Portal Users."""
	user = user or frappe.session.user
	group = settings.contractor_group()
	if user == GUEST or not group or frappe.db.get_value(USER, user, "user_type") == DESK_USER:
		return []

	# The Portal User rows behind the Supplier form's Portal Users: ERPNext's own documents read them this way.
	suppliers = frappe.get_all(PORTAL_USER, filters={"user": user, "parenttype": SUPPLIER}, pluck="parent")
	if not suppliers:
		return []

	return frappe.get_all(
		SUPPLIER,
		filters={
			"name": ("in", suppliers),
			"disabled": 0,
			"supplier_group": ("in", explorer.groups_under(group)),
		},
		order_by="name asc",
		pluck="name",
	)


def is_contractor_user(user: str | None = None) -> bool:
	return bool(contractors_of(user))


def home_page(user: str | None = None) -> str | None:
	"""Hook `get_website_user_home_page`: a contractor user lands on Field Service after any sign-in. Anyone else gets
	None, so Frappe's own landing stays."""
	return FIELD_SERVICE if is_contractor_user(user) else None


def not_field_staff_message() -> str:
	"""What a person who may not use Field Service is told, by its page and by its job calls."""
	return _("Field Service is for field staff and contractors. Ask the office if you need access.")


def check_contractor() -> list[str]:
	"""The caller's contractors. A person who has none is told Field Service is not for them (a permission error)."""
	companies = contractors_of()
	if not companies:
		frappe.throw(not_field_staff_message(), frappe.PermissionError)

	return companies

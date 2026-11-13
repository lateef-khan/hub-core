# License: MIT
"""Who the money pages answer: every person ERPNext's portal shows the Purchase Orders and Purchase Invoices rows to.

ERPNext's two rows carry the role Supplier (its portal menu, `standard_portal_menu_items`), and a row is shown to a person
who holds the role. That is a Supplier user, contractor or not, and a desk user who holds the role (an Administrator holds
every role). A guest is shown neither row and signs in first, as ERPNext's own pages ask.

A contractor user is answered too when they lack the role: the pages answered them before they were opened to the role, so
the office's work is not undone by a missing role.

A desk user's lists are read by their own rights, as ERPNext's own list reads them (`is_desk_user`); every other person's are
the documents of the Suppliers whose Portal Users hold them.
"""

import frappe
from frappe import _

from hub_erp.service.contractors.contractor_user import DESK_USER, GUEST, USER, is_contractor_user

# The role on ERPNext's Purchase Orders and Purchase Invoices rows.
SUPPLIER_ROLE = "Supplier"


def sees_the_rows() -> bool:
	user = frappe.session.user
	if user == GUEST:
		return False

	return SUPPLIER_ROLE in frappe.get_roles(user) or is_contractor_user(user)


def is_desk_user() -> bool:
	return frappe.db.get_value(USER, frappe.session.user, "user_type") == DESK_USER


def not_for_you_message() -> str:
	"""What a person who is shown neither row is told, by the calls and by the page opened by its own name."""
	return _("Purchase Orders and Purchase Invoices are for suppliers. Ask the office if you need access.")


def check_viewer() -> None:
	"""A person who is shown neither row is told so (a permission error)."""
	if not sees_the_rows():
		frappe.throw(not_for_you_message(), frappe.PermissionError)

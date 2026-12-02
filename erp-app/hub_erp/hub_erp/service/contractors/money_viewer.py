# License: MIT
"""Who the money pages answer: every person the ERP's portal shows the Purchase Orders and Purchase Invoices rows to.

The ERP's two rows carry the role Supplier (its portal menu, `standard_portal_menu_items`), and a row is shown to a person
who holds the role. Hub Core keeps that role in the role table (`SUPPLIER_MONEY` in access/choices.py, default Supplier), so
a company app that changes the roles of its portal rows changes it there. That is a Supplier user, contractor or not, and a desk user who holds the role (an Administrator holds
every role). A guest is shown neither row and signs in first, as the ERP's own pages ask.

A desk user's lists are read by their own rights, as the ERP's own list reads them (`is_desk_user`, the ERP's own
`is_website_user` turned round); every other person's are the documents of the Suppliers whose Portal Users hold them.
"""

import frappe
from erpnext.controllers.website_list_for_contact import is_website_user
from frappe import _

from hub_erp.access.choices import SUPPLIER_MONEY, holds
from hub_erp.service.contractors.contractor_user import GUEST


def sees_the_rows() -> bool:
	if frappe.session.user == GUEST:
		return False

	return holds(SUPPLIER_MONEY)


def is_desk_user() -> bool:
	return not is_website_user()


def not_for_you_message() -> str:
	"""What a person who is shown neither row is told, by the calls and by the page opened by its own name."""
	return _("Purchase Orders and Purchase Invoices are for suppliers. Ask the office if you need access.")


def check_viewer() -> None:
	"""A person who is shown neither row is told so (a permission error)."""
	if not sees_the_rows():
		frappe.throw(not_for_you_message(), frappe.PermissionError)

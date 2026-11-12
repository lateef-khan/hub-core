# License: MIT
"""The page of a contractor user's Purchase Orders and Purchase Invoices. `service/contractors/money_page.py` serves it at ERPNext's
own portal rows, `/purchase-orders` and `/purchase-invoices`, and at the page of one record under each; the app is
`frontend/src/pages/contractor_money/`, and what it reads is `service/contractors/money.py`. The page is also open at its own name,
`/contractor_money`, and refuses anyone who is no contractor user there (a guest is sent to the login page by Frappe's own
refusal page)."""

import frappe
from frappe import _

from hub_erp.service.contractors import money_page
from hub_erp.service.contractors.contractor_user import is_contractor_user

no_cache = 1
sitemap = 0


def get_context(context):
	if not is_contractor_user():
		frappe.throw(
			_(
				"Purchase Orders and Purchase Invoices are for contractors. Ask the office if you need access."
			),
			frappe.PermissionError,
		)

	context.no_cache = 1
	context.show_sidebar = True
	invoices = money_page.address().startswith("purchase-invoices")
	context.title = _("Purchase Invoices") if invoices else _("Purchase Orders")
	# Not named `boot`: the base template's own `boot` is Frappe's.
	context.contractor_money_boot = {"user": frappe.session.user}

	return context

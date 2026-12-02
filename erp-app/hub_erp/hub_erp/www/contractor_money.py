# License: MIT
"""The page of the Purchase Orders and Purchase Invoices of the people the ERP shows those two rows to. `service/contractors/money_page.py`
serves it at the ERP's own portal rows, `/purchase-orders` and `/purchase-invoices`, and at the page of one record under each; the app is
`frontend/src/pages/contractor_money/`, and what it reads is `service/contractors/money.py`. The page is also open at its own name,
`/contractor_money`, and refuses anyone who is shown neither row there (a guest is sent to the login page by the framework's own
refusal page)."""

import frappe
from frappe import _

from hub_erp.service.contractors import money_page
from hub_erp.service.contractors.money_viewer import not_for_you_message, sees_the_rows

no_cache = 1
sitemap = 0


def get_context(context):
	if not sees_the_rows():
		frappe.throw(not_for_you_message(), frappe.PermissionError)

	context.no_cache = 1
	context.show_sidebar = True
	invoices = money_page.address().startswith("purchase-invoices")
	context.title = _("Purchase Invoices") if invoices else _("Purchase Orders")
	# Not named `boot`: the base template's own `boot` is the framework's.
	context.contractor_money_boot = {"user": frappe.session.user}

	return context

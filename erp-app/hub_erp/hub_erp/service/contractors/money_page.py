# License: MIT
"""Puts Hub Core's Vue pages on ERPNext's own portal rows for every person who is shown them: `/purchase-orders` and
`/purchase-invoices` (the Purchase Orders and Purchase Invoices rows of ERPNext's portal menu, role Supplier), and the page of
one record under each. The app is `frontend/src/pages/contractor_money/`; the website page that holds it is `www/contractor_money.html`.

Why a page renderer and not a route rule. ERPNext's `website_route_rules` already send these addresses to its own list and its
`order` page, and Frappe turns the rules of every app into one list in the order the apps are installed (ERPNext first, then
Hub Core) and takes the first rule that matches. A Hub Core rule for the same address is behind ERPNext's and never wins. A page
renderer (the `page_renderer` hook) is asked before Frappe's own renderers, so it can answer for an address its route rules
already resolved. It is also asked for every address, so it checks the address first and reads the database only for these.

Who is answered is `money_viewer.sees_the_rows`: whoever holds the role of the rows, a Supplier user or a desk user, and a
contractor user who lacks it. A person who is shown neither row (a Customer, a guest) is not answered here: ERPNext's own list and
page serve them as before, a guest with ERPNext's sign-in. The pages show each person the records ERPNext's own page showed them
(`money.py`).
"""

import frappe
from frappe.website.page_renderers.base_renderer import BaseRenderer
from frappe.website.page_renderers.template_page import TemplatePage

from hub_erp.service.contractors.money_viewer import sees_the_rows

# The addresses of ERPNext's two rows, as Frappe writes the path of a request (no slash at either end).
ROWS = ("purchase-orders", "purchase-invoices")

# `www/contractor_money.html`: the page the app mounts in.
TEMPLATE = "contractor_money"


def address() -> str:
	"""The address Frappe is resolving, before any route rule changed it. Frappe's side menu marks its own row by this."""
	return (getattr(frappe.local, "path", None) or "").strip("/")


def is_money_address(path: str | None = None) -> bool:
	"""Whether the address is one of the two rows, or a record under one."""
	path = address() if path is None else path.strip("/")

	return path.split("/")[0] in ROWS


class ContractorMoneyPage(BaseRenderer):
	"""Renders the money page for a person who is shown the two rows, at the rows and under them (`page_renderer` in hooks.py)."""

	def can_render(self) -> bool:
		return is_money_address() and sees_the_rows()

	def render(self):
		page = TemplatePage(TEMPLATE, self.http_status_code)
		# The page is for the address the person asked for, so its menu row, its canonical link and its title are that address's.
		page.path = address()

		return page.render()

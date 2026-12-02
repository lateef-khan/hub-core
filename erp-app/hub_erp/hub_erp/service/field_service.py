# License: MIT
"""Who may open Field Service, and what its page tells the app: the website page `/field-service`
(`www/field_service.py`), for technicians and contractors.

Anyone who may read a Task opens the page and sees what `phone_visit` gives them, with their own rights. A contractor
user (`contractors/contractor_user.py`) opens it too and sees what `contractors/portal.py` gives them. A guest goes to
the login page and back. Anyone else, a Customer for one, is told Field Service is not for them (a permission error, with the office's sentence).
"""

from urllib.parse import urlencode

import frappe

from hub_erp.access.choices import FIELD_SERVICE, holds
from hub_erp.service.contractors.contractor_user import contractors_of, is_contractor_user

PAGE = "/field-service"
# A technician's row in the portal menu. A contractor's row is the `standard_portal_menu_items` row for Supplier in hooks.py.
ROW = {"title": "Field Service", "route": PAGE, "reference_doctype": "Task"}


def may_open(user: str | None = None) -> bool:
	"""Whether the person may read a Task, or is a contractor user. A guest may not."""
	user = user or frappe.session.user
	if user == "Guest":
		return False

	return bool(frappe.has_permission("Task", "read", user=user)) or is_contractor_user(user)


def has_app_permission() -> bool:
	"""The app drawer's Portal tile `has_permission` (`add_to_apps_screen` in hooks.py). The tile shows to the people the
	portal menu shows a "Field Service" row to: a technician (`add_field_service_row`), and those with the role of a hook row
	for the page (the contractor's Supplier row)."""
	if holds(FIELD_SERVICE):
		return True

	rows = [*frappe.get_hooks("standard_portal_menu_items"), *frappe.get_hooks("portal_menu_items")]
	roles = set(frappe.get_roles())

	return any(row.get("route") == PAGE and row.get("role") in roles for row in rows)


def add_field_service_row(context) -> None:
	"""`update_website_context` hook: a technician, a person with a role of the table's `field_service` row, gets the
	"Field Service" row last in the portal menu, unless the menu has one already (a contractor's). A static hook row could
	name one fixed role only, and the framework caches each person's menu, so the row is added here, after the framework builds the
	sidebar (frappe/website/page_renderers/base_template_page.py), to a new list: the cached menu is left as it is. A page
	with no sidebar, or with a Website Sidebar of its own in place of the portal menu, is left alone."""
	rows = context.get("sidebar_items")
	if rows is None or context.get("website_sidebar"):
		return

	if any(row.get("route") == PAGE for row in rows) or not holds(FIELD_SERVICE):
		return

	context.sidebar_items = [*rows, ROW]


def login_url(path: str | None) -> str:
	"""The login page, which brings the person back to `path` (the page or one of its jobs) once they sign in."""
	back = path if path and (path == PAGE or path.startswith(f"{PAGE}/")) else PAGE
	return "/login?" + urlencode({"redirect-to": back})


def page_boot(user: str | None = None) -> dict:
	"""What the page's app reads at its start: who is signed in and, for a contractor user, their contractors (the page
	then makes its calls to `contractors/portal.py`). The company's name, the person's name and the theme are the
	portal's own, on its header."""
	user = user or frappe.session.user
	companies = contractors_of(user)

	return {"user": user, "is_contractor": bool(companies), "companies": companies}

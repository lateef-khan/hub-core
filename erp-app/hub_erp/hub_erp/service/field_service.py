# License: MIT
"""Who may open Field Service, and what its page tells the app: the website page `/field-service`
(`www/field_service.py`), for technicians and contractors.

Anyone who may read a Task opens the page and sees what `phone_visit` gives them, with their own rights. A contractor
user (`contractors/contractor_user.py`) opens it too and sees what `contractors/portal.py` gives them. A guest goes to
the login page and back. Anyone else, a Customer for one, is told Field Service is not for them (a permission error, with the office's sentence).
"""

from urllib.parse import urlencode

import frappe

from hub_erp.service.contractors.contractor_user import contractors_of, is_contractor_user

PAGE = "/field-service"


def may_open(user: str | None = None) -> bool:
	"""Whether the person may read a Task, or is a contractor user. A guest may not."""
	user = user or frappe.session.user
	if user == "Guest":
		return False

	return bool(frappe.has_permission("Task", "read", user=user)) or is_contractor_user(user)


def has_app_permission() -> bool:
	"""The app drawer's Portal tile `has_permission` (`add_to_apps_screen` in hooks.py). Portal menu rows show by role only,
	so the tile shows to the people the portal menu shows a "Field Service" row to: those with the role of one of its rows."""
	rows = [*frappe.get_hooks("standard_portal_menu_items"), *frappe.get_hooks("portal_menu_items")]
	roles = set(frappe.get_roles())

	return any(row.get("route") == PAGE and row.get("role") in roles for row in rows)


def update_website_context(context) -> None:
	"""`update_website_context` hook: a person with both roles of the Field Service rows sees one row. Frappe adds each row whose
	role the person has and does not merge rows with one route (`get_portal_sidebar_items`, frappe/website/utils.py), and a Portal
	Settings row holds one role. Frappe builds the page's sidebar before it runs this hook, so this drops the repeats of the row
	and leaves every other row, and every page with no sidebar, as it is."""
	rows = context.get("sidebar_items")
	if not rows:
		return

	seen = False
	kept = []
	for row in rows:
		if row.get("route") == PAGE:
			if seen:
				continue

			seen = True

		kept.append(row)

	context.sidebar_items = kept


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

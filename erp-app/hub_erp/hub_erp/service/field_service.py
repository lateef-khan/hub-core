# License: MIT
"""Who may open Field Service, and what its page tells the app: the website page `/field-service`
(`www/field_service.py`), for technicians and contractors.

Anyone who may read a Task opens the page and sees what `phone_visit` gives them, with their own rights. A contractor
user (`contractors/contractor_user.py`) opens it too and sees what `contractors/portal.py` gives them. A guest goes to
the login page and back. Anyone else, a Customer for one, is told Field Service is not for them (a permission error, with the office's sentence).
"""

from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.utils import get_fullname

from hub_erp.app_drawer.app_brands import APP_BRANDS
from hub_erp.service.contractors.contractor_user import contractors_of, is_contractor_user

PAGE = "/field-service"
DESK = "/desk"
DESK_USER = "System User"
DEFAULT_THEME = "Light"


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


def login_url(path: str | None) -> str:
	"""The login page, which brings the person back to `path` (the page or one of its jobs) once they sign in."""
	back = path if path and (path == PAGE or path.startswith(f"{PAGE}/")) else PAGE
	return "/login?" + urlencode({"redirect-to": back})


def page_boot(user: str | None = None) -> dict:
	"""What the page's app reads at its start: who is signed in, the company's name and logo (from ERPNext's own
	branding), the user's Desk theme, the first row of the Apps menu, and, for a contractor user, their contractors (the
	page then makes its calls to `contractors/portal.py`)."""
	user = user or frappe.session.user
	erp = APP_BRANDS["erpnext"]
	companies = contractors_of(user)

	return {
		"user": user,
		"full_name": get_fullname(user),
		"brand_name": brand_name(),
		"brand_logo": frappe.get_website_settings("app_logo") or None,
		"is_desk_user": frappe.get_cached_value("User", user, "user_type") == DESK_USER,
		"desk_theme": frappe.db.get_value("User", user, "desk_theme") or DEFAULT_THEME,
		"desk": {"title": erp.title, "logo": erp.logo, "route": DESK},
		"is_contractor": bool(companies),
		"companies": companies,
	}


def brand_name() -> str:
	"""The company's name as Website Settings, then System Settings, hold it (`branding/apply_brand.py` sets both)."""
	return (
		frappe.get_website_settings("app_name")
		or frappe.get_system_settings("app_name")
		or _("Field Service")
	)

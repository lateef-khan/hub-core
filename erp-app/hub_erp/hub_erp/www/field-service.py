# License: MIT
# ruff: noqa: N999 -- the file name is the URL `/field-service`; Frappe takes a www page's route from its file name.
"""Field Service: `/field-service` is the job list and `/field-service/<job>` one job (`website_route_rules` in hooks.py). The
app is `frontend/src/pages/field_service/`; who may open it and what it is told at its start is `service/field_service.py`."""

import frappe
from frappe import _

from hub_erp.service import field_service

no_cache = 1
sitemap = 0


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = field_service.login_url(frappe.local.request.path)
		raise frappe.Redirect

	if not field_service.may_open():
		raise frappe.PermissionError

	context.no_cache = 1
	context.show_sidebar = False
	context.title = _("Field Service")
	# Not named `boot`: the base template's own `boot` is Frappe's.
	context.field_service_boot = field_service.page_boot()

	return context

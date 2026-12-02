# License: MIT
"""Field Service: `/field-service` is the job list and `/field-service/<job>` one job (`website_route_rules` in hooks.py). The
app is `frontend/src/pages/field_service/`; who may open it and what it is told at its start is `service/field_service.py`."""

import frappe
from frappe import _

from hub_erp.service import field_service
from hub_erp.service.contractors.contractor_user import not_field_staff_message

no_cache = 1
sitemap = 0


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = field_service.login_url(frappe.local.request.path)
		raise frappe.Redirect

	if not field_service.may_open():
		frappe.throw(not_field_staff_message(), frappe.PermissionError)

	context.no_cache = 1
	context.show_sidebar = True
	context.title = _("Field Service")
	# Not named `boot`: the base template's own `boot` is the framework's.
	context.field_service_boot = field_service.page_boot()

	return context

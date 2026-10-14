# License: MIT

import frappe

from hub_sign_in.origin import normalize_origin

no_cache = 1


def get_context(context):
	"""Ends this browser's session, then lets the page tell the Hub."""
	if frappe.session.user != "Guest":
		frappe.local.login_manager.logout()
		# A GET is rolled back unless told otherwise, and the session row must go.
		frappe.local.flags.commit = True

	context.hub_origin = normalize_origin(frappe.conf.get("hub_origin"))

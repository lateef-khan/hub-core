# License: MIT

import frappe

from hub_sign_in.hub_apps.parse_hub_apps import parse_hub_apps
from hub_sign_in.origin.normalize_origin import normalize_origin


def get_context(context):
	"""Ends this browser's session, then lets the page tell the Hub."""
	if frappe.session.user != "Guest":
		frappe.local.login_manager.logout()
		# A GET is rolled back unless told otherwise, and the session row must go.
		frappe.local.flags.commit = True

	context.hub_origin = normalize_origin(frappe.conf.get("hub_origin"))
	# One session serves every app on the site, and the Launcher's sign-out page URL is the same for
	# each frame, so the page cannot tell which app's frame it is in: it reports all of them.
	context.apps = list(parse_hub_apps(frappe.conf.get("hub_apps")))

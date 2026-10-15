# License: MIT

import frappe
from werkzeug.exceptions import abort
from werkzeug.utils import redirect

from hub_sign_in.hub_login import default_app, hub_app_for_request, hub_login_location, parse_hub_apps


def send_to_hub():
	"""A `before_request` hook: a signed-out visitor on `/login`, or on an app's own page, goes to the Hub's sign-in page."""
	request = frappe.request
	apps = parse_hub_apps(frappe.conf.get("hub_apps"))
	app = hub_app_for_request(
		request.method,
		request.path,
		frappe.session.user,
		request.args.get("local"),
		request.args.get("redirect-to"),
		apps,
		default_app(frappe.conf.get("hub_default_app"), apps),
	)
	if not app:
		return

	location = hub_login_location(frappe.conf.get("hub_login_url"), app)
	if not location:
		return

	response = redirect(location, 302)
	response.headers["Cache-Control"] = "no-store"
	abort(response)

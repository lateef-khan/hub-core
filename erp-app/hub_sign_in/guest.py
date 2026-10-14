# License: MIT

import frappe
from werkzeug.exceptions import abort
from werkzeug.utils import redirect

from hub_sign_in.hub_login import goes_to_hub, hub_login_location


def send_to_hub():
	"""A `before_request` hook: a signed-out visitor on `/login` goes to the Hub's sign-in page."""
	request = frappe.request
	if not goes_to_hub(request.method, request.path, frappe.session.user, request.args.get("local")):
		return

	location = hub_login_location(frappe.conf.get("hub_login_url"))
	if not location:
		return

	response = redirect(location, 302)
	response.headers["Cache-Control"] = "no-store"
	abort(response)

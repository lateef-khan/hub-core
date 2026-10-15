# License: MIT

import time

import frappe
from frappe import _

from hub_sign_in.hub_apps.default_app import default_app
from hub_sign_in.hub_apps.parse_hub_apps import parse_hub_apps
from hub_sign_in.note_sign_in.note import unverified_app, verify_note
from hub_sign_in.note_sign_in.types.note_refused import NoteRefused
from hub_sign_in.signed_out_redirect.hub_login_location import hub_login_location


class CacheJtiStore:
	"""Remembers used `jti` values in Frappe's cache (Redis) until their note would have expired."""

	def claim(self, jti: str, ttl_seconds: int) -> bool:
		key = frappe.cache.make_key(f"hub_sign_in:jti:{jti}")
		return bool(frappe.cache.set(key, 1, nx=True, ex=ttl_seconds))


def _is_enabled(user: str) -> bool:
	return bool(frappe.db.get_value("User", user, "enabled"))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def sign_in(note: str):
	"""Signs in the user named by a note from the Hub, then redirects to the landing path of the note's app."""
	apps = parse_hub_apps(frappe.conf.get("hub_apps"))
	try:
		user, app = verify_note(
			note,
			frappe.conf.get("hub_secret"),
			apps=apps,
			now=time.time(),
			is_enabled=_is_enabled,
			store=CacheJtiStore(),
		)
	except NoteRefused as refused:
		frappe.logger("hub_sign_in").info("refused: %s", refused)
		# Back to the Hub's sign-in page, which asks the Hub again. A second refusal soon after is
		# the Launcher's loop guard's to stop, and it shows "could not sign in" instead. The refused
		# note's own app, when the site lists it, so the frame that asked is the one that asks again.
		app = unverified_app(note, apps) or default_app(frappe.conf.get("hub_default_app"), apps)
		hub_login = hub_login_location(frappe.conf.get("hub_login_url"), app)
		if hub_login:
			frappe.local.response["type"] = "redirect"
			frappe.local.response["location"] = hub_login
			return
		frappe.throw(
			_("This sign-in link is not valid. Open the app again from the Hub."),
			frappe.AuthenticationError,
		)

	frappe.local.login_manager.login_as(user)
	# A GET is rolled back unless told otherwise, and the session row must stay.
	frappe.local.flags.commit = True
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = apps[app]

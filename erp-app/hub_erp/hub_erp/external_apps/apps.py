# License: MIT
"""The apps the drawer opens in a frame inside the ERP (such as Desk): which ones a user sees, and
the one whitelisted call the framed page makes.

An entry shows only while the site config has the addresses its frame needs, and only for a user with
one of its roles. The boot entries are added in `extend_bootinfo`, which the framework runs on every page
load after it has read the cached boot, so a change to the record or to the site config reaches a
signed-in user on the next load. Nothing here depends on the boot cache.
"""

import frappe

from hub_erp.external_apps.access import is_allowed
from hub_erp.external_apps.settings_record import read_apps
from hub_erp.external_apps.site_urls import read_site_urls, resolve_url, sign_out_urls
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.external_apps.types.site_urls import SiteUrls

ROUTE = "/desk/external-app/"
SEQUENCE_ID = 500
NO_ACCESS = "You do not have access to this app."


def visible_apps(apps: list[ExternalApp], site_urls: SiteUrls, user: str, user_roles) -> list[ExternalApp]:
	"""The apps this user may open, whose frame address the site config can fill in."""
	return [
		app
		for app in apps
		if resolve_url(app.url, site_urls) is not None and is_allowed(app, user, user_roles)
	]


def boot_entries(apps: list[ExternalApp]) -> list[dict]:
	"""Entries for `bootinfo.app_data`, shaped like the framework's own. Empty `dock` and `desk_route`: no sidebar."""
	return [
		{
			"on_apps_screen": True,
			"sequence_id": SEQUENCE_ID,
			"app_name": f"external_{app.app_id}",
			"app_title": app.title,
			"app_route": ROUTE + app.app_id,
			"desk_route": "",
			"app_logo_url": app.logo,
			"dock": [],
		}
		for app in apps
	]


def get_apps_entries(apps: list[ExternalApp]) -> list[dict]:
	"""Entries for `frappe.apps.get_apps()`, shaped like its own."""
	return [
		{"name": f"external_{app.app_id}", "title": app.title, "logo": app.logo, "route": ROUTE + app.app_id}
		for app in apps
	]


def _visible_now() -> list[ExternalApp]:
	return visible_apps(read_apps(), _site_urls(), frappe.session.user, frappe.get_roles())


def _site_urls() -> SiteUrls:
	return read_site_urls(frappe.conf)


def external_app_entries() -> list[dict]:
	"""What `get_branded_apps` adds to `frappe.apps.get_apps()`."""
	return get_apps_entries(_visible_now())


def extend_boot(bootinfo) -> None:
	"""`extend_bootinfo` hook: the drawer's entries, and the pages the sign-out loads in hidden frames."""
	bootinfo["app_data"] = [*(bootinfo.get("app_data") or []), *boot_entries(_visible_now())]
	bootinfo["external_apps_sign_out"] = sign_out_urls(_site_urls())


@frappe.whitelist()
def get_external_app(app_id: str) -> dict:
	"""The title, tile icon and frame address of one app, for the page that frames it. 403 without one of its roles."""
	site_urls = _site_urls()
	for app in read_apps():
		if app.app_id != app_id:
			continue
		url = resolve_url(app.url, site_urls)
		if url is not None and is_allowed(app, frappe.session.user, frappe.get_roles()):
			return {"title": app.title, "logo": app.logo, "url": url}
		break
	frappe.throw(NO_ACCESS, frappe.PermissionError)

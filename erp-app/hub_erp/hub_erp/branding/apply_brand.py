# License: MIT
"""Puts the company's name and logo where the framework shows its own.

Desk's login page, navbar and tab then show the company and not "Frappe". Frappe CRM, when it is
installed, is set the same way, through FCRM Settings' Branding tab: its name, logo and favicon.

Two marks of the ERP are text, not a logo, and go the same way. An email ends with "Sent via ERPNext"
unless System Settings turns the standard footer off (saving it sets the default the mail code reads).
A website page, the login page among them, ends with "Built on Frappe" unless Website Settings
has its own "powered by" text.
"""

from pathlib import Path

import frappe

from hub_erp.branding.brand_fields import ACCENT_FIELD, GRAY_FIELD
from hub_erp.branding.brand_logo import ensure_logo_file
from hub_erp.branding.types.brand import Brand

CRM_APP = "crm"
CRM_SETTINGS = "FCRM Settings"


def wanted_settings(
	name: str, file_url: str, with_crm: bool, accent: str = "", gray: str = ""
) -> dict[str, dict[str, str | int]]:
	"""The values to set, by Single DocType. The logo is also the favicon, the splash and the banner.

	Website Settings' app name and System Settings' app name are the page title and the "Login to"
	heading. Website Settings' footer_powered replaces "Built on Frappe" with the company's copyright.
	FCRM Settings only `with_crm`: without the CRM app the site has no such DocType.
	The theme's Accent and Gray only when brand.env gives them, so a theme set by hand in Website Settings stays.
	"""
	settings = {
		"System Settings": {"app_name": name, "disable_standard_email_footer": 1},
		"Website Settings": {
			"app_name": name,
			"app_logo": file_url,
			"splash_image": file_url,
			"banner_image": file_url,
			"favicon": file_url,
			"footer_powered": f"© {name}",
		},
		"Navbar Settings": {"app_logo": file_url},
	}
	if accent:
		settings["Website Settings"][ACCENT_FIELD] = accent
		settings["Website Settings"][GRAY_FIELD] = gray
	if with_crm:
		settings[CRM_SETTINGS] = {"brand_name": name, "brand_logo": file_url, "favicon": file_url}
	return settings


def apply_brand(brand: Brand) -> list[str]:
	"""Returns the DocTypes it saved. A document that already has the values is not saved."""
	file_url = ensure_logo_file(brand.logo_file_name, Path(brand.logo_path).read_bytes())
	with_crm = CRM_APP in frappe.get_installed_apps()
	changed = []
	for doctype, values in wanted_settings(brand.name, file_url, with_crm, brand.accent, brand.gray).items():
		doc = frappe.get_single(doctype)
		if all(doc.get(field) == value for field, value in values.items()):
			continue
		doc.update(values)
		doc.save()
		changed.append(doctype)
	return changed

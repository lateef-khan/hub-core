# License: MIT
"""Takes Website Settings' old Brand Color field (`hub_brand_color`) off a site that had it, now that the theme is two
Radix scales, Accent and Gray (`branding/brand_fields.py`). Its value is not carried over: site setup writes Accent and
Gray from brand/brand.env (docs/erp-app/brand.md, "Theme")."""

import frappe

FIELD = "Website Settings-hub_brand_color"


def execute():
	frappe.delete_doc("Custom Field", FIELD, force=True, ignore_permissions=True, ignore_missing=True)

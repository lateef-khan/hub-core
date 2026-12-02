# License: MIT
"""The company's main color: a Color field on Website Settings, next to the site's name and logo.

Why there. The framework has no setting that colors the Desk: Navbar Settings' only color is the announcement bar's, and
Website Theme's `primary_color` reaches only website pages, through a whole compiled Bootstrap theme that would also
restyle the shop. Website Settings already holds the brand the framework shows (`app_name`, `app_logo`, set by
`apply_brand.py`), and the framework's own Color field gives the picker. The field is made on every install and migrate
(`hooks.py`); the framework's `create_custom_fields` brings it back to this declaration, so a second run changes nothing.

Saving Website Settings checks the color (its `validate` hook): white text must read on it, and a color close to a
status color is saved with a warning.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.branding.brand_color import brand_color_problem, near_status_colors

WEBSITE_SETTINGS = "Website Settings"
BRAND_COLOR_FIELD = "hub_brand_color"


def apply_brand_fields() -> None:
	"""The `after_install` and `after_migrate` hook."""
	create_custom_fields({WEBSITE_SETTINGS: [brand_color_field()]})


def brand_color_field() -> dict:
	return {
		"fieldname": BRAND_COLOR_FIELD,
		"fieldtype": "Color",
		"label": "Brand Color",
		"description": "The one main color of the Desk and the sign-in page: the sidebar, primary buttons, links and "
		"the focus ring. White text must read on it. Empty: the ERP's own look.",
		"insert_after": "app_logo",
	}


def validate_brand_color(doc, method=None) -> None:
	"""Website Settings' `validate` hook."""
	color = doc.get(BRAND_COLOR_FIELD)
	if not color:
		return

	problem = brand_color_problem(color)
	if problem:
		frappe.throw(problem, title=_("Brand Color"))

	statuses = near_status_colors(color)
	if statuses:
		frappe.msgprint(
			_(
				"Brand Color {0} is close to the {1} status color. A primary button in it can be read as a status."
			).format(color, ", ".join(statuses)),
			title=_("Brand Color"),
			indicator="orange",
		)

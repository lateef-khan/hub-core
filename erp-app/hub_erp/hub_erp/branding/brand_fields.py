# License: MIT
"""The theme's two settings: Accent and Gray, Select fields on Website Settings next to the site's name and logo. Each
names a Radix Colors scale (`radix.py`).

Why there. The framework has no setting that colors the Desk: Navbar Settings' only color is the announcement bar's, and
Website Theme's `primary_color` reaches only website pages, through a whole compiled Bootstrap theme that would also
restyle the shop. Website Settings already holds the brand the framework shows (`app_name`, `app_logo`, set by
`apply_brand.py`). The fields are made on every install and migrate (`hooks.py`); the framework's `create_custom_fields`
brings them back to this declaration, so a second run changes nothing. A Select field keeps a value to its options.

Saving Website Settings checks the pair (its `validate` hook): both or neither, and an accent that looks like the problem
color is saved with a warning.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.branding.radix import accents, grays, looks_like_problem

WEBSITE_SETTINGS = "Website Settings"
ACCENT_FIELD = "hub_accent"
GRAY_FIELD = "hub_gray"


def apply_brand_fields() -> None:
	"""The `after_install` and `after_migrate` hook."""
	create_custom_fields({WEBSITE_SETTINGS: theme_fields()})


def theme_fields() -> list[dict]:
	return [
		{
			"fieldname": ACCENT_FIELD,
			"fieldtype": "Select",
			"label": "Accent",
			"options": "\n" + "\n".join(accents()),
			"description": "The theme's color: a Radix Colors scale (radix-ui.com/colors). It colors the primary "
			"button, the selected item, links, the focus ring and checkboxes on the Desk and the sign-in page. "
			"Empty, with Gray empty: the ERP's own look.",
			"insert_after": "app_logo",
		},
		{
			"fieldname": GRAY_FIELD,
			"fieldtype": "Select",
			"label": "Gray",
			"options": "\n" + "\n".join(grays()),
			"description": "The theme's grays: a Radix Colors gray scale. It paints the pages, panels, lines and text.",
			"insert_after": ACCENT_FIELD,
		},
	]


def validate_theme(doc, method=None) -> None:
	"""Website Settings' `validate` hook."""
	accent = doc.get(ACCENT_FIELD)
	gray = doc.get(GRAY_FIELD)
	if bool(accent) != bool(gray):
		frappe.throw(_("Pick both an Accent and a Gray, or neither."), title=_("Theme"))

	if accent and looks_like_problem(accent):
		frappe.msgprint(problem_look_warning(accent), title=_("Theme"), indicator="orange")


def problem_look_warning(accent: str) -> str:
	"""Said on save and by site setup."""
	return _(
		"The accent {0} is close to red and to tomato: the problem color will look like the accent."
	).format(accent)

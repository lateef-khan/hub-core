# License: MIT
"""The theme: one main color, Website Settings' Brand Color (`brand_fields.py`), drives Frappe 16's own design tokens.

Frappe loads two stylesheets on every page: `/hub_desk_theme.css` on the Desk (`app_include_css`) and
`/hub_web_theme.css` on website pages (`web_include_css`). Each is a `www` page, so it is made for each request.
With no color set each is empty and Frappe's own look stays. With a color, each imports the fonts and its theme file
(`public/css/`) and sets `--hub-brand`; every other shade is made from it in the browser. The theme files never name
a color of their own for the brand. See docs/brand.md, "Theme".
"""

import frappe

from hub_erp.branding.brand_color import brand_color_problem
from hub_erp.branding.brand_fields import BRAND_COLOR_FIELD

FONTS = "/assets/hub_erp/css/hub_fonts.css"
DESK_THEME = "/assets/hub_erp/css/hub_desk_theme.css"
WEB_THEME = "/assets/hub_erp/css/hub_web_theme.css"


def site_brand_color() -> str:
	"""The site's main color, #RRGGBB. Empty when none is set, or when the saved value is not one the check would let
	through (set with `db.set_value`): the value goes into CSS as it is."""
	color = frappe.get_website_settings(BRAND_COLOR_FIELD) or ""

	return color if color and brand_color_problem(color) is None else ""


def stylesheet_context(context, theme: str) -> None:
	"""The context of a theme stylesheet page: the color, and the files it imports when there is one."""
	context.hub_brand_color = site_brand_color()
	context.hub_imports = [FONTS, theme] if context.hub_brand_color else []

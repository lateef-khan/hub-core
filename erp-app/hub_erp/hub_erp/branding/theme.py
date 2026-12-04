# License: MIT
"""The theme: Website Settings' Accent and Gray (`brand_fields.py`), two Radix Colors scales, drive the design tokens of
the framework version 16.

The framework loads two stylesheets on every page: `/hub_desk_theme.css` on the Desk (`app_include_css`) and
`/hub_web_theme.css` on website pages (`web_include_css`). Each is a `www` page, so it is made for each request.
With no scales set each is empty and the framework's own look stays. With them, each imports its theme file
(`public/css/`) and sets the theme's inputs (`radix.theme_values`): the Desk in light and dark, website pages in light
(the framework's website pages have no dark mode). The theme files map Radix's steps onto the framework's tokens and
never name a color of their own. See docs/erp-app/brand.md, "Theme".
"""

import frappe

from hub_erp.branding.brand_fields import ACCENT_FIELD, GRAY_FIELD
from hub_erp.branding.radix import accents, grays, theme_values

DESK_THEME = "/assets/hub_erp/css/hub_desk_theme.css"
WEB_THEME = "/assets/hub_erp/css/hub_web_theme.css"


def site_theme() -> tuple[str, str] | None:
	"""The site's accent and gray scale names. None when either is not set, or is not a Radix scale (a value set with
	`db.set_value`): it would go into CSS as it is."""
	accent = frappe.get_website_settings(ACCENT_FIELD) or ""
	gray = frappe.get_website_settings(GRAY_FIELD) or ""

	return (accent, gray) if accent in accents() and gray in grays() else None


def stylesheet_context(context, theme: str, with_dark: bool) -> None:
	"""The context of a theme stylesheet page: the file it imports and the inputs, when a theme is set."""
	pair = site_theme()
	context.hub_imports = [theme] if pair else []
	context.hub_light = theme_values(*pair, "light") if pair else {}
	context.hub_dark = theme_values(*pair, "dark") if pair and with_dark else {}

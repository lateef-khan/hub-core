# License: MIT
"""`/hub_desk_theme.css`: the Desk theme, loaded on every Desk page (`app_include_css`). See branding/theme.py."""

from hub_erp.branding.theme import DESK_THEME, stylesheet_context

no_cache = 1
sitemap = 0


def get_context(context):
	stylesheet_context(context, DESK_THEME, with_dark=True)

	return context

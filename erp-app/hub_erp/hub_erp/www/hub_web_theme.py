# License: MIT
"""`/hub_web_theme.css`: the theme's layer for the framework's UI kit pages on the website (`web_include_css`), the company's
sign-in page among them. See branding/theme.py."""

from hub_erp.branding.theme import WEB_THEME, stylesheet_context

no_cache = 1
sitemap = 0


def get_context(context):
	stylesheet_context(context, WEB_THEME, with_dark=False)

	return context

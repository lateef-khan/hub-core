# License: MIT
"""The seam of the theme: the two stylesheets Frappe loads on every page, `/hub_desk_theme.css` (Desk, `app_include_css`)
and `/hub_web_theme.css` (website pages, `web_include_css`), rendered as Frappe renders a `www` page: the page's
`get_context`, then its template."""

import re
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import jinja2
import pytest

from hub_erp import hooks
from hub_erp.www import hub_desk_theme, hub_web_theme

APP = Path(hooks.__file__).parent
WWW = APP / "www"
CSS = APP / "public" / "css"


def render(page, color):
	"""The stylesheet a site whose Website Settings' Brand Color is `color` serves."""
	with mock.patch("hub_erp.branding.theme.frappe") as frappe:
		frappe.get_website_settings.side_effect = lambda field: color if field == "hub_brand_color" else None
		context = SimpleNamespace(build_version="1700000000")
		page.get_context(context)

	template = jinja2.Environment(loader=jinja2.FileSystemLoader(WWW)).get_template(
		f"{page.__name__.rsplit('.', 1)[1]}.css"
	)

	return template.render(vars(context))


@pytest.mark.parametrize("page", [hub_desk_theme, hub_web_theme])
def test_with_no_brand_color_the_stylesheet_is_empty_and_frappes_look_stays(page):
	assert render(page, None).strip() == ""


@pytest.mark.parametrize("page", [hub_desk_theme, hub_web_theme])
def test_a_color_that_is_not_hex_turns_nothing_on(page):
	assert render(page, "red;}body{display:none").strip() == ""


def test_the_desk_gets_the_fonts_the_theme_and_the_company_color():
	assert render(hub_desk_theme, "#015BB5").split() == [
		"@import",
		'url("/assets/hub_erp/css/hub_fonts.css?v=1700000000");',
		"@import",
		'url("/assets/hub_erp/css/hub_desk_theme.css?v=1700000000");',
		":root",
		"{",
		"--hub-brand:",
		"#015BB5;",
		"}",
	]


def test_a_website_page_gets_the_frappe_ui_layer_of_the_same_color():
	assert 'url("/assets/hub_erp/css/hub_web_theme.css?v=1700000000")' in render(hub_web_theme, "#015BB5")


def _custom_properties(block: str) -> set[str]:
	return set(re.findall(r"(--[\w-]+)\s*:", block))


def _blocks(css: str, selector: str) -> str:
	"""Every declaration block whose selector list is exactly `selector`, joined."""
	pattern = re.escape(selector).replace(r"\ ", r"\s*") + r"\s*\{([^}]*)\}"
	return "".join(re.findall(pattern, css))


def test_every_token_the_desk_theme_sets_for_light_is_set_for_dark_too():
	"""The theme report's rule: the light block matches `:root`, which also matches in dark, so a token missing from the
	dark block keeps its light value in dark mode."""
	css = re.sub(r"/\*.*?\*/", "", (CSS / "hub_desk_theme.css").read_text(), flags=re.DOTALL)
	light = _custom_properties(_blocks(css, ':root, [data-theme="light"]'))
	dark = _custom_properties(_blocks(css, '[data-theme="dark"]'))

	assert light - dark == set()

# License: MIT
"""The seam of the theme: the two stylesheets the framework loads on every page, `/hub_desk_theme.css` (Desk, `app_include_css`)
and `/hub_web_theme.css` (website pages, `web_include_css`), rendered as the framework renders a `www` page: the page's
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


def render(page, accent, gray):
	"""The stylesheet a site whose Website Settings' Accent and Gray are `accent` and `gray` serves."""
	saved = {"hub_accent": accent, "hub_gray": gray}
	with mock.patch("hub_erp.branding.theme.frappe") as frappe:
		frappe.get_website_settings.side_effect = saved.get
		context = SimpleNamespace(build_version="1700000000")
		page.get_context(context)

	template = jinja2.Environment(loader=jinja2.FileSystemLoader(WWW)).get_template(
		f"{page.__name__.rsplit('.', 1)[1]}.css"
	)

	return template.render(vars(context))


def _declarations(css: str, selector: str) -> dict[str, str]:
	"""The custom properties the block with exactly this selector list sets."""
	block = _blocks(css, selector)
	return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block))


@pytest.mark.parametrize("page", [hub_desk_theme, hub_web_theme])
def test_with_no_theme_the_stylesheet_is_empty_and_the_framework_s_look_stays(page):
	assert render(page, None, None).strip() == ""


@pytest.mark.parametrize("page", [hub_desk_theme, hub_web_theme])
@pytest.mark.parametrize(
	("accent", "gray"), [("red;}body{display:none", "slate"), ("iris", None), ("slate", "iris")]
)
def test_a_saved_value_that_is_not_a_radix_pair_turns_nothing_on(page, accent, gray):
	assert render(page, accent, gray).strip() == ""


def test_the_desk_gets_the_theme_and_radix_s_light_and_dark_scales():
	css = render(hub_desk_theme, "iris", "slate")

	assert css.lstrip().startswith('@import url("/assets/hub_erp/css/hub_desk_theme.css?v=1700000000");')
	assert _declarations(css, ':root, [data-theme="light"]')["--hub-accent-9"] == "#5b5bd6"
	assert _declarations(css, ':root, [data-theme="light"]')["--hub-gray-2"] == "#f9f9fb"
	assert _declarations(css, '[data-theme="dark"]')["--hub-gray-1"] == "#111113"


def test_a_website_page_gets_the_ui_kit_layer_in_light_only():
	"""The framework's website pages have no dark mode."""
	css = render(hub_web_theme, "iris", "slate")

	assert 'url("/assets/hub_erp/css/hub_web_theme.css?v=1700000000")' in css
	assert _declarations(css, ':root, [data-theme="light"]')["--hub-accent-9"] == "#5b5bd6"
	assert "dark" not in css


def _custom_properties(block: str) -> set[str]:
	return set(re.findall(r"(--[\w-]+)\s*:", block))


def _blocks(css: str, selector: str) -> str:
	"""Every declaration block whose selector list is exactly `selector`, joined."""
	pattern = re.escape(selector).replace(r"\ ", r"\s*") + r"\s*\{([^}]*)\}"
	return "".join(re.findall(pattern, css))


def test_every_token_the_desk_theme_sets_for_light_is_set_for_dark_too():
	"""The light block matches `:root`, which also matches in dark, so a token missing from the dark block keeps its light
	value in dark mode."""
	css = re.sub(r"/\*.*?\*/", "", (CSS / "hub_desk_theme.css").read_text(), flags=re.DOTALL)
	light = _custom_properties(_blocks(css, ':root, [data-theme="light"]'))
	dark = _custom_properties(_blocks(css, '[data-theme="dark"]'))

	assert light - dark == set()

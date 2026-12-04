# License: MIT

import pytest

from hub_erp.branding.brand import load_brand
from hub_erp.branding.types.brand import Brand
from hub_erp.shared.types.setup_error import SetupError

ENVIRON = {
	"HUB_ERP_ENV": "prod",
	"BRAND_NAME": "Acme",
	"BRAND_LOGO_FILE": "acme-logo.png",
	"BRAND_LOGO_PATH": "/tmp/brand-logo",
}


def test_the_brand_is_what_the_site_setup_script_passes_in():
	assert load_brand(ENVIRON) == Brand("Acme", "acme-logo.png", "/tmp/brand-logo")


@pytest.mark.parametrize(
	("name", "source"),
	[
		("BRAND_NAME", "from brand/brand.env"),
		("BRAND_LOGO_FILE", "from brand/brand.env"),
		("BRAND_LOGO_PATH", "The site setup script sets it"),
	],
)
def test_a_missing_value_stops_setup_before_anything_is_named_wrongly(name, source):
	environ = {key: value for key, value in ENVIRON.items() if key != name}
	with pytest.raises(SetupError, match=f"^{name} is empty.*{source}"):
		load_brand(environ)


def test_the_theme_is_the_two_radix_scales_brand_env_gives():
	brand = load_brand({**ENVIRON, "BRAND_ACCENT": "indigo", "BRAND_GRAY": "slate"})
	assert (brand.accent, brand.gray) == ("indigo", "slate")


def test_with_no_theme_the_brand_has_none_and_the_site_s_is_left_alone():
	assert (load_brand(ENVIRON).accent, load_brand(ENVIRON).gray) == ("", "")


@pytest.mark.parametrize("given", [{"BRAND_ACCENT": "indigo"}, {"BRAND_GRAY": "slate"}])
def test_one_scale_without_the_other_stops_setup(given):
	with pytest.raises(SetupError, match=r"^BRAND_ACCENT and BRAND_GRAY: give both, or neither"):
		load_brand({**ENVIRON, **given})


def test_a_name_that_is_not_a_radix_accent_stops_setup():
	with pytest.raises(SetupError, match=r"^BRAND_ACCENT: '#015BB5' is not a Radix accent scale"):
		load_brand({**ENVIRON, "BRAND_ACCENT": "#015BB5", "BRAND_GRAY": "slate"})


def test_a_gray_that_is_not_a_radix_gray_stops_setup():
	with pytest.raises(SetupError, match=r"^BRAND_GRAY: 'indigo' is not a Radix gray scale"):
		load_brand({**ENVIRON, "BRAND_ACCENT": "iris", "BRAND_GRAY": "indigo"})

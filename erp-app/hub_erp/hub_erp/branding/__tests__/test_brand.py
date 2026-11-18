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


def test_the_main_color_is_what_brand_env_gives():
	assert load_brand({**ENVIRON, "BRAND_COLOR": "#015BB5"}).color == "#015BB5"


def test_with_no_main_color_the_brand_has_none_and_frappes_look_stays():
	assert load_brand(ENVIRON).color == ""


def test_a_main_color_white_text_cannot_be_read_on_stops_setup():
	with pytest.raises(SetupError, match=r"^BRAND_COLOR: White text on #F5C400 has a contrast of 1\.64:1"):
		load_brand({**ENVIRON, "BRAND_COLOR": "#F5C400"})

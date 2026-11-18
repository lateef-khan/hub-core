# License: MIT

from collections.abc import Mapping

from hub_erp.branding.brand_color import brand_color_problem
from hub_erp.branding.types.brand import Brand
from hub_erp.shared.types.setup_error import SetupError

FROM_BRAND_ENV = "The site setup script passes it in from brand/brand.env."
SET_BY_SETUP_SCRIPT = "The site setup script sets it."


def load_brand(environ: Mapping[str, str]) -> Brand:
	"""BRAND_NAME, BRAND_LOGO_FILE and BRAND_LOGO_PATH, which the site setup script reads from the
	company's brand/ folder and passes in, and BRAND_COLOR, the main color, which may be left out."""
	color = environ.get("BRAND_COLOR", "").strip()
	problem = brand_color_problem(color) if color else None
	if problem:
		raise SetupError(f"BRAND_COLOR: {problem}")

	return Brand(
		name=_read_brand_value(environ, "BRAND_NAME", FROM_BRAND_ENV),
		logo_file_name=_read_brand_value(environ, "BRAND_LOGO_FILE", FROM_BRAND_ENV),
		logo_path=_read_brand_value(environ, "BRAND_LOGO_PATH", SET_BY_SETUP_SCRIPT),
		color=color,
	)


def _read_brand_value(environ: Mapping[str, str], name: str, source: str) -> str:
	value = environ.get(name, "").strip()
	if not value:
		raise SetupError(f"{name} is empty. {source}")
	return value

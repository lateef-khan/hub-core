# License: MIT

from collections.abc import Mapping

from hub_erp.branding.radix import accents, grays
from hub_erp.branding.types.brand import Brand
from hub_erp.shared.types.setup_error import SetupError

FROM_BRAND_ENV = "The site setup script passes it in from brand/brand.env."
SET_BY_SETUP_SCRIPT = "The site setup script sets it."


def load_brand(environ: Mapping[str, str]) -> Brand:
	"""BRAND_NAME, BRAND_LOGO_FILE and BRAND_LOGO_PATH, which the site setup script reads from the
	company's brand/ folder and passes in, and BRAND_ACCENT and BRAND_GRAY, the theme's Radix scales, which may
	both be left out."""
	accent = environ.get("BRAND_ACCENT", "").strip()
	gray = environ.get("BRAND_GRAY", "").strip()
	if bool(accent) != bool(gray):
		raise SetupError("BRAND_ACCENT and BRAND_GRAY: give both, or neither. " + FROM_BRAND_ENV)
	if accent and accent not in accents():
		raise SetupError(
			f"BRAND_ACCENT: {accent!r} is not a Radix accent scale. Pick one of {', '.join(accents())}."
		)
	if gray and gray not in grays():
		raise SetupError(f"BRAND_GRAY: {gray!r} is not a Radix gray scale. Pick one of {', '.join(grays())}.")

	return Brand(
		name=_read_brand_value(environ, "BRAND_NAME", FROM_BRAND_ENV),
		logo_file_name=_read_brand_value(environ, "BRAND_LOGO_FILE", FROM_BRAND_ENV),
		logo_path=_read_brand_value(environ, "BRAND_LOGO_PATH", SET_BY_SETUP_SCRIPT),
		accent=accent,
		gray=gray,
	)


def _read_brand_value(environ: Mapping[str, str], name: str, source: str) -> str:
	value = environ.get(name, "").strip()
	if not value:
		raise SetupError(f"{name} is empty. {source}")
	return value

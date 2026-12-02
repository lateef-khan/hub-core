# License: MIT
"""The shop look: the Website Theme "Hub Shop", white and black, with pill buttons.

The theme is data, not code. Its SCSS lives in `theme/overrides.scss` (Bootstrap variables, compiled before
Bootstrap) and `theme/custom.scss` (rules, compiled after the website styles). Every install and migrate
writes those two files into the record, so the files in git are the source of truth, and saves the theme
only when a file changed (the framework compiles the theme on save).

The colours are four Color records, made once. A company that wants another accent points the theme's
Primary Color at its own Color record, or changes the record's value; this step never writes either back.

Website Settings points at the theme only while its Website Theme is empty or the framework's own "Standard". A
theme a person chose there stays.

The theme sets no Google Font: that makes every visitor's browser call fonts.googleapis.com.
"""

from pathlib import Path

import frappe

THEME_DOCTYPE = "Website Theme"
COLOR_DOCTYPE = "Color"
WEBSITE_SETTINGS = "Website Settings"

THEME_NAME = "Hub Shop"
# The framework's own theme: the one a site has until someone picks another.
STANDARD_THEME = "Standard"

THEME_DIR = Path(__file__).parent / "theme"

# Color name -> hex value. Created when missing; an existing record is the company's to change.
COLORS = {
	"Shop Black": "#000000",
	"Shop Ink": "#1d1d1f",
	"Shop Grey": "#f5f5f7",
	"Shop White": "#ffffff",
}

# The theme's settings, written when the record is made. The framework version 16 does not read Light Color, so it is
# set only to keep the form complete; overrides.scss sets $light.
THEME_FIELDS = {
	"custom": 1,
	"primary_color": "Shop Black",
	"text_color": "Shop Ink",
	"dark_color": "Shop Black",
	"light_color": "Shop Grey",
	"background_color": "Shop White",
	"button_rounded_corners": 1,
	"button_shadows": 0,
	"button_gradients": 0,
}


def shop_scss() -> dict[str, str]:
	"""The theme's two SCSS fields, read from the files."""
	return {
		"custom_overrides": (THEME_DIR / "overrides.scss").read_text(encoding="utf-8"),
		"custom_scss": (THEME_DIR / "custom.scss").read_text(encoding="utf-8"),
	}


def apply_shop_theme() -> list[str]:
	"""The `after_install` and `after_migrate` step. Returns what it made or wrote; a second run returns none."""
	done = [f"Color {name}" for name, hex_value in COLORS.items() if _ensure_color(name, hex_value)]
	if _sync_theme():
		done.append(f"{THEME_DOCTYPE} {THEME_NAME}")
	if _use_theme():
		done.append(f"{WEBSITE_SETTINGS} theme")
	return done


def _ensure_color(name: str, hex_value: str) -> bool:
	if frappe.db.exists(COLOR_DOCTYPE, name):
		return False
	frappe.get_doc({"doctype": COLOR_DOCTYPE, "name": name, "color": hex_value}).insert()
	return True


def _sync_theme() -> bool:
	"""Makes the theme, or puts the files' SCSS into it. Saves only when the SCSS differs."""
	scss = shop_scss()
	if not frappe.db.exists(THEME_DOCTYPE, THEME_NAME):
		frappe.get_doc({"doctype": THEME_DOCTYPE, "theme": THEME_NAME, **THEME_FIELDS, **scss}).insert()
		return True
	theme = frappe.get_doc(THEME_DOCTYPE, THEME_NAME)
	if all((theme.get(field) or "") == value for field, value in scss.items()):
		return False
	theme.update(scss)
	theme.save()
	return True


def _use_theme() -> bool:
	"""Switches the site to the theme when no one has chosen another."""
	current = frappe.db.get_single_value(WEBSITE_SETTINGS, "website_theme")
	if current and current != STANDARD_THEME:
		return False
	settings = frappe.get_single(WEBSITE_SETTINGS)
	settings.website_theme = THEME_NAME
	settings.save()
	return True

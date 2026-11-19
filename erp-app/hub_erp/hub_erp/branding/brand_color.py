# License: MIT
"""The checks on the company's one main color, the Desk theme's `--hub-brand` (docs/erp-app/brand.md, "Theme").

The theme puts white text on the color (the primary button), so a color white text cannot be read on is refused:
WCAG AA asks 4.5:1 for text. A color whose hue is close to a status color (green paid, amber waiting, red problem)
is allowed, with a warning: a primary button in that color can be read as a status.
"""

import math
import re

HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")

MIN_WHITE_TEXT_CONTRAST = 4.5

# The status hues of the theme's badges (`--h-green`, `--h-amber`, `--h-red` in public/css/hub_desk_theme.css), as
# OKLCH hue angles.
STATUS_HUES = {"red": 25, "amber": 75, "green": 150}

# How far, in degrees of OKLCH hue, a color may be from a status hue before it no longer reads as that status. Burnt
# orange (#C2410C, hue 38) is 37 from amber and pine (#1F6F5C, hue 174) 24 from green: the theme report calls both close.
NEAR_HUE = 40

# Below this OKLCH chroma a color is a gray: its hue is noise, not a color a person sees.
MIN_CHROMA = 0.03


def brand_color_problem(color: str) -> str | None:
	"""Why `color` cannot be the main color, or None when it can."""
	if not HEX_COLOR.fullmatch(color):
		return f"{color!r} is not a color. Give it as #RRGGBB, such as #015BB5."

	ratio = white_text_contrast(color)
	if ratio < MIN_WHITE_TEXT_CONTRAST:
		return (
			f"White text on {color} has a contrast of {ratio:.2f}:1. "
			f"Pick a darker color: buttons need {MIN_WHITE_TEXT_CONTRAST}:1."
		)

	return None


def white_text_contrast(color: str) -> float:
	"""The WCAG 2 contrast ratio of white text on `color` (#RRGGBB)."""
	red, green, blue = _linear_rgb(color)
	luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue

	return 1.05 / (luminance + 0.05)


def near_status_colors(color: str) -> list[str]:
	"""The status colors whose hue `color` (#RRGGBB) is close to, nearest first."""
	chroma, hue = _oklch_chroma_hue(color)
	if chroma < MIN_CHROMA:
		return []

	distances = {status: _hue_distance(hue, status_hue) for status, status_hue in STATUS_HUES.items()}

	return sorted(
		(status for status, distance in distances.items() if distance <= NEAR_HUE), key=distances.get
	)


def _linear_rgb(color: str) -> tuple[float, float, float]:
	"""The sRGB channels of #RRGGBB, made linear (the sRGB transfer function undone)."""
	channels = (int(color[index : index + 2], 16) / 255 for index in (1, 3, 5))

	return tuple(
		value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels
	)


def _oklch_chroma_hue(color: str) -> tuple[float, float]:
	"""Chroma and hue (degrees) of #RRGGBB in OKLCH, the space the theme's shades are made in. Björn Ottosson's
	matrices (https://bottosson.github.io/posts/oklab/)."""
	red, green, blue = _linear_rgb(color)
	long_cone = (0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue) ** (1 / 3)
	medium_cone = (0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue) ** (1 / 3)
	short_cone = (0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue) ** (1 / 3)

	a = 1.9779984951 * long_cone - 2.4285922050 * medium_cone + 0.4505937099 * short_cone
	b = 0.0259040371 * long_cone + 0.7827717662 * medium_cone - 0.8086757660 * short_cone

	return math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _hue_distance(first: float, second: float) -> float:
	difference = abs(first - second) % 360

	return min(difference, 360 - difference)

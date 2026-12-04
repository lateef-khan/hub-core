# License: MIT
"""The theme's colors: two Radix Colors scales (https://www.radix-ui.com/colors), the company's Accent and Gray, and the
values the theme stylesheet reads, light and dark (docs/erp-app/brand.md, "Theme").

Radix gives each scale 12 steps with fixed jobs: 1-2 backgrounds, 3-5 components, 6-8 borders, 9-10 solids, 11-12 text.
Each scale has a light and a dark version, so one map of steps serves both modes. `public/css/hub_desk_theme.css` is
that map. The theme uses Radix's steps as shipped: Radix sets their contrast to its APCA targets, so Hub Core moves
no step. The scales are `data/radix_colors.json`: Radix's published values from `@radix-ui/colors` 3.0.0, with
its notice in `data/RADIX-COLORS-LICENSE`.
"""

import json
import math
from functools import cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "radix_colors.json"

MODES = ("light", "dark")

# Text on a solid (step 9) fill: white, but dark on Radix's five bright scales. The values are Radix Themes' own
# `--<scale>-contrast` (@radix-ui/themes 3.3.0, MIT, Copyright (c) 2023 WorkOS), the same in light and dark.
WHITE = "#ffffff"
BRIGHT_CONTRAST = {
	"amber": "#21201c",
	"yellow": "#21201c",
	"lime": "#1d211c",
	"mint": "#1a211e",
	"sky": "#1c2024",
}

# How near (OKLab distance x100) the accent's step 9 may be to red's before "problem" takes tomato. Radix's red is the
# problem color; tomato is Radix's other red, orange-red.
NEAR_RED = 10

# The chart colors: the accent, then the first of these that is CHART_APART or more from each color already picked,
# until CHART_HUES are picked; then the gray. Each at its solid step, 9.
CHART_POOL = ("blue", "teal", "amber", "plum", "orange", "grass", "violet", "cyan", "gold", "brown")
CHART_APART = 12
CHART_HUES = 5

# The status scales and the steps the theme reads of them: 3 the badge fill, 11 badge and colored text, 9 a solid, 2
# and 6 the kit's error box, 12 strong text. "red" is the problem scale: Radix red, or tomato (`problem_scale`).
STATUSES = ("green", "amber", "red", "blue", "violet")
STATUS_STEPS = (2, 3, 6, 9, 11, 12)


@cache
def _data() -> dict:
	return json.loads(DATA.read_text())


def accents() -> tuple[str, ...]:
	return tuple(_data()["accents"])


def grays() -> tuple[str, ...]:
	return tuple(_data()["grays"])


def step(scale: str, mode: str, number: int) -> str:
	"""Step `number` (1 to 12) of a Radix scale, as #rrggbb."""
	return _data()["scales"][scale][mode][number - 1]


def contrast_color(scale: str) -> str:
	"""The text color on the scale's solid step, as Radix Themes sets it."""
	return BRIGHT_CONTRAST.get(scale, WHITE)


def distance(first: str, second: str) -> float:
	"""How far apart two #RRGGBB colors look: their OKLab distance x100 (Radix's custom generator uses the same unit)."""
	return math.dist(_oklab(first), _oklab(second)) * 100


def problem_scale(accent: str) -> str:
	"""The "problem" status color: Radix red, or tomato when the accent would look like red."""
	return "tomato" if _near(accent, "red") else "red"


def looks_like_problem(accent: str) -> bool:
	"""Whether the accent looks like red and like tomato, so the problem color looks like the accent whichever it is."""
	return _near(accent, "red") and _near(accent, "tomato")


def chart_scales(accent: str, gray: str) -> list[str]:
	"""The six chart colors' scales: the accent, the pool's first ones apart from each picked, then the gray."""
	picked = [accent]
	for scale in CHART_POOL:
		if len(picked) == CHART_HUES:
			break
		if all(distance(step(scale, "light", 9), step(other, "light", 9)) >= CHART_APART for other in picked):
			picked.append(scale)

	return [*picked, gray]


def theme_values(accent: str, gray: str, mode: str) -> dict[str, str]:
	"""Every input of the theme stylesheet for one mode, by CSS custom property."""
	values = {}
	for number in range(1, 13):
		values[f"--hub-gray-{number}"] = step(gray, mode, number)
		values[f"--hub-accent-{number}"] = step(accent, mode, number)
	values["--hub-accent-contrast"] = contrast_color(accent)

	for status in STATUSES:
		scale = problem_scale(accent) if status == "red" else status
		for number in STATUS_STEPS:
			values[f"--hub-{status}-{number}"] = step(scale, mode, number)

	for index, scale in enumerate(chart_scales(accent, gray), start=1):
		values[f"--hub-chart-{index}"] = step(scale, mode, 9)

	return values


def _near(accent: str, scale: str) -> bool:
	return distance(step(accent, "light", 9), step(scale, "light", 9)) < NEAR_RED


def _linear_rgb(color: str) -> tuple[float, float, float]:
	"""The sRGB channels of #RRGGBB, made linear (the sRGB transfer function undone)."""
	channels = (int(color[index : index + 2], 16) / 255 for index in (1, 3, 5))

	return tuple(
		value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels
	)


def _oklab(color: str) -> tuple[float, float, float]:
	"""#RRGGBB in OKLab. Björn Ottosson's matrices (https://bottosson.github.io/posts/oklab/)."""
	red, green, blue = _linear_rgb(color)
	long_cone = (0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue) ** (1 / 3)
	medium_cone = (0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue) ** (1 / 3)
	short_cone = (0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue) ** (1 / 3)

	return (
		0.2104542553 * long_cone + 0.7936177850 * medium_cone - 0.0040720468 * short_cone,
		1.9779984951 * long_cone - 2.4285922050 * medium_cone + 0.4505937099 * short_cone,
		0.0259040371 * long_cone + 0.7827717662 * medium_cone - 0.8086757660 * short_cone,
	)

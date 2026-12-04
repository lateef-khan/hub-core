# License: MIT
"""The seam of the theme's colors: `radix.theme_values`, the inputs the theme stylesheet gets for an Accent and a Gray,
and the problem-color rule. The expected colors are Radix's published values (https://www.radix-ui.com/colors and
Radix Themes' `--<scale>-contrast`); the distances and problem colors are the theme report's ("Status colors")."""

import pytest

from hub_erp.branding import radix


def test_the_scales_are_the_25_radix_accents_and_the_6_radix_grays():
	assert len(radix.accents()) == 25
	assert radix.grays() == ("gray", "mauve", "slate", "sage", "olive", "sand")


def test_iris_and_slate_give_radix_s_published_steps_in_light():
	values = radix.theme_values("iris", "slate", "light")

	assert values["--hub-accent-9"] == "#5b5bd6"
	assert values["--hub-accent-11"] == "#5753c6"
	assert values["--hub-gray-2"] == "#f9f9fb"
	assert values["--hub-gray-12"] == "#1c2024"


def test_iris_and_slate_give_radix_s_own_dark_scales_in_dark():
	values = radix.theme_values("iris", "slate", "dark")

	assert values["--hub-accent-9"] == "#5b5bd6"
	assert values["--hub-accent-11"] == "#b1a9ff"
	assert values["--hub-gray-1"] == "#111113"
	assert values["--hub-gray-12"] == "#edeef0"


@pytest.mark.parametrize(
	("accent", "text"),
	[
		("iris", "#ffffff"),
		("crimson", "#ffffff"),
		("amber", "#21201c"),
		("yellow", "#21201c"),
		("lime", "#1d211c"),
		("mint", "#1a211e"),
		("sky", "#1c2024"),
	],
)
def test_text_on_the_accent_s_solid_is_radix_themes_own_contrast_color(accent, text):
	for mode in radix.MODES:
		assert radix.theme_values(accent, "slate", mode)["--hub-accent-contrast"] == text


@pytest.mark.parametrize(
	("accent", "to_red"),
	[("ruby", 3.4), ("crimson", 7.9), ("plum", 19.9), ("iris", 31.1)],
)
def test_the_distance_to_red_is_the_one_the_report_measured(accent, to_red):
	assert radix.distance(radix.step(accent, "light", 9), radix.step("red", "light", 9)) == pytest.approx(
		to_red, abs=0.05
	)


@pytest.mark.parametrize(
	("accent", "problem"),
	[("ruby", "tomato"), ("crimson", "tomato"), ("plum", "red"), ("iris", "red"), ("indigo", "red")],
)
def test_the_problem_color_is_red_unless_the_accent_looks_like_red(accent, problem):
	assert radix.problem_scale(accent) == problem


def test_a_crimson_theme_shows_a_problem_in_radix_tomato():
	assert radix.theme_values("crimson", "mauve", "light")["--hub-red-9"] == "#e54d2e"


@pytest.mark.parametrize(("accent", "warned"), [("ruby", True), ("crimson", False), ("iris", False)])
def test_only_an_accent_close_to_red_and_tomato_both_looks_like_the_problem_color(accent, warned):
	assert radix.looks_like_problem(accent) is warned


def test_the_charts_start_with_the_accent_and_end_with_the_gray():
	values = radix.theme_values("iris", "slate", "light")

	assert values["--hub-chart-1"] == "#5b5bd6"
	assert values["--hub-chart-6"] == "#8b8d98"

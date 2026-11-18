# License: MIT

import pytest

from hub_erp.branding.brand_color import brand_color_problem, near_status_colors, white_text_contrast

# The contrast of white text on each sample company color, measured in the browser for the approved Desk theme
# (hubcore-theme-mockup report, "Brand samples and contrast"), and the too-light color of the sign-in page report.
MEASURED_WHITE_TEXT = [
	("#015BB5", 6.64),
	("#2A4D7F", 8.51),
	("#1F6F5C", 6.02),
	("#8A2C3B", 8.39),
	("#C2410C", 5.18),
	("#4B3FA0", 8.34),
	("#0E7490", 5.36),
	("#2E7D32", 5.13),
	("#3F51B5", 6.87),
	("#F5C400", 1.64),
]


@pytest.mark.parametrize(("color", "ratio"), MEASURED_WHITE_TEXT)
def test_white_text_contrast_is_the_ratio_measured_on_the_board(color, ratio):
	assert white_text_contrast(color) == pytest.approx(ratio, abs=0.005)


@pytest.mark.parametrize(
	("color", "status"),
	[("#2E7D32", "green"), ("#1F6F5C", "green"), ("#C2410C", "amber"), ("#8A2C3B", "red")],
)
def test_a_color_the_report_calls_close_to_a_status_color_names_it(color, status):
	assert status in near_status_colors(color)


@pytest.mark.parametrize("color", ["#015BB5", "#2A4D7F", "#3F51B5"])
def test_the_blues_and_indigos_are_clear_of_every_status_color(color):
	assert near_status_colors(color) == []


def test_a_gray_has_no_hue_and_so_is_close_to_no_status_color():
	assert near_status_colors("#777777") == []


def test_a_color_white_text_reads_on_has_no_problem():
	assert brand_color_problem("#015BB5") is None


def test_a_color_too_light_for_white_text_is_refused_with_its_ratio():
	assert brand_color_problem("#F5C400") == (
		"White text on #F5C400 has a contrast of 1.64:1. Pick a darker color: buttons need 4.5:1."
	)


@pytest.mark.parametrize("color", ["015BB5", "#15B", "blue", "oklch(0.48 0.16 255.5)", "#015BB5 "])
def test_a_value_that_is_not_a_hex_color_is_refused(color):
	assert brand_color_problem(color) == f"{color!r} is not a color. Give it as #RRGGBB, such as #015BB5."

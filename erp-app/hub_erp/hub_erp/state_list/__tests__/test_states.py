# License: MIT
"""The seam is `resolve` and `options`: what a person or a feed typed, and a country's rows of the list, in; the stored code,
or a refusal, out. Every row and every expected value is from ISO 3166-2 (https://www.iso.org/iso-3166-country-codes.html):
United States `US-TX` Texas, Canada `CA-ON` Ontario, Germany `DE-BY` Bayern."""

import pytest

from hub_erp.state_list.states import options, resolve

US = [("US-TX", "Texas"), ("US-NY", "New York"), ("US-WA", "Washington"), ("US-DC", "District of Columbia")]
# A made-up country with one name on two rows, to show that an unclear name is refused.
TWICE = [("XX-01", "Springfield"), ("XX-02", "Springfield"), ("XX-03", "Salem")]


@pytest.mark.parametrize(
	"typed",
	["TX", "tx", "Texas", "texas", " Texas ", "US-TX", "us-tx"],
)
def test_every_way_to_name_texas_is_the_code_tx(typed):
	assert resolve(typed, "US", US) == "TX"


def test_a_name_with_inner_spaces_matches():
	assert resolve("new   york", "us", US) == "NY"


def test_the_country_code_may_be_in_lower_case_as_frappes_country_list_keeps_it():
	assert resolve("Texas", "us", US) == "TX"


@pytest.mark.parametrize("typed", ["Texsa", "TX.", "CA-ON", "Ontario", "Wash"])
def test_a_state_not_on_the_countrys_list_is_refused(typed):
	assert resolve(typed, "US", US) is None


def test_a_code_of_another_country_is_not_this_countrys_state():
	canada = [("CA-ON", "Ontario"), ("CA-QC", "Québec")]

	assert resolve("US-TX", "CA", canada) is None
	assert resolve("ON", "CA", canada) == "ON"


def test_a_name_that_matches_two_rows_is_refused():
	assert resolve("Springfield", "XX", TWICE) is None
	assert resolve("Salem", "XX", TWICE) == "03"


def test_a_blank_state_stays_blank():
	assert resolve("", "US", US) == ""
	assert resolve("   ", "US", US) == ""


def test_a_country_with_no_rows_refuses_any_state():
	assert resolve("Texas", "AQ", []) is None


def test_the_options_show_the_name_and_hold_the_code_in_name_order():
	assert options(US, "US") == [
		{"value": "DC", "label": "District of Columbia"},
		{"value": "NY", "label": "New York"},
		{"value": "TX", "label": "Texas"},
		{"value": "WA", "label": "Washington"},
	]

# License: MIT

import pytest

from hub_erp.service.contractors import ranking as module


def test_postal_code_prefixes_are_split_on_commas_semicolons_and_spaces():
	assert module.prefixes_of("787, 786;sw1a\n 90") == ["787", "786", "SW1A", "90"]
	assert module.prefixes_of(None) == []
	assert module.prefixes_of(" , ") == []


@pytest.mark.parametrize(
	("prefixes", "postal_code", "expected"),
	[
		(["787", "786"], "78704", "787"),
		(["786"], "78704", ""),
		(["7", "787"], "78704", "787"),
		(["SW1A"], "sw1a 1aa", "SW1A"),
		(["787"], "", ""),
		([], "78704", ""),
	],
)
def test_the_postal_code_is_in_the_area_when_it_starts_with_a_prefix(prefixes, postal_code, expected):
	assert module.postal_match(prefixes, postal_code) == expected


def test_a_territory_serves_the_territories_under_it_and_the_nearest_is_named():
	area = ["Austin", "Texas", "United States", "All Territories"]
	assert module.territory_match(["Texas"], area) == "Texas"
	assert module.territory_match(["United States", "Austin"], area) == "Austin"
	assert module.territory_match(["Ohio"], area) == ""
	assert module.territory_match(["Texas"], []) == ""


# The ranked list of the design's mock (the rep's journey report, section 14.4): a visit at 78704 for a T85, whose model
# skill FixRight and No Price Yet have.
def test_those_who_serve_the_area_come_first_then_those_with_the_skills_then_the_cheaper():
	rows = [
		{"supplier_name": "Hill Country Service", "serves_area": "", "has_skills": 0, "estimate": 165.0},
		{"supplier_name": "Bay Gym Techs", "serves_area": "787", "has_skills": 0, "estimate": 150.0},
		{
			"supplier_name": "FixRight Fitness Repair",
			"serves_area": "787",
			"has_skills": 1,
			"estimate": 191.5,
		},
		{"supplier_name": "No Price Yet", "serves_area": "787", "has_skills": 1, "estimate": None},
		{"supplier_name": "Cheap Faraway", "serves_area": "", "has_skills": 0, "estimate": 20.0},
	]
	assert [row["supplier_name"] for row in sorted(rows, key=module.rank_key)] == [
		"FixRight Fitness Repair",
		"No Price Yet",
		"Bay Gym Techs",
		"Cheap Faraway",
		"Hill Country Service",
	]


def test_more_nice_to_have_skills_rank_higher_than_a_lower_estimate():
	rows = [
		{"supplier_name": "A", "serves_area": "787", "has_skills": 1, "nice_count": 0, "estimate": 100.0},
		{"supplier_name": "B", "serves_area": "787", "has_skills": 1, "nice_count": 2, "estimate": 300.0},
		{"supplier_name": "C", "serves_area": "787", "has_skills": 1, "nice_count": 1, "estimate": 200.0},
	]
	assert [row["supplier_name"] for row in sorted(rows, key=module.rank_key)] == ["B", "C", "A"]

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


# The ranked list of the design's mock (section 14.4): a visit at 78704 for a T85, whose model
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


def test_a_rule_whose_price_step_comes_first_ranks_the_cheaper_before_those_who_serve_the_area():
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
	steps = module.RankingSteps(order=(module.PRICE, module.AREA, module.SKILLS))

	assert [row["supplier_name"] for row in sorted(rows, key=lambda row: module.rank_key(row, steps))] == [
		"Cheap Faraway",
		"Bay Gym Techs",
		"Hill Country Service",
		"FixRight Fitness Repair",
		"No Price Yet",
	]


def test_more_nice_to_have_skills_rank_higher_than_a_lower_estimate():
	rows = [
		{"supplier_name": "A", "serves_area": "787", "has_skills": 1, "nice_count": 0, "estimate": 100.0},
		{"supplier_name": "B", "serves_area": "787", "has_skills": 1, "nice_count": 2, "estimate": 300.0},
		{"supplier_name": "C", "serves_area": "787", "has_skills": 1, "nice_count": 1, "estimate": 200.0},
	]
	assert [row["supplier_name"] for row in sorted(rows, key=module.rank_key)] == ["B", "C", "A"]


@pytest.mark.parametrize(
	("prefixes", "postal_code", "length", "expected"),
	[
		(["787"], "78704", 3, "787"),
		(["7870"], "78704", 3, ""),
		(["7870"], "78704", 0, "7870"),
		(["78"], "78704", 3, "78"),
	],
)
def test_a_prefix_length_compares_only_the_start_of_the_postal_code(prefixes, postal_code, length, expected):
	assert module.postal_match(prefixes, postal_code, length) == expected


# The plan's preferred contractors: the dealer's rows, each with a priority (1 first) and an optional area.
DEALER_ROWS = [
	{"contractor": "Bay Gym Techs", "priority": 2},
	{"contractor": "FixRight", "priority": 1, "postal_code_prefixes": "787"},
	{"contractor": "Hill Country", "priority": 1, "territory": "Texas"},
	{"contractor": "Bay Gym Techs", "priority": 1, "postal_code_prefixes": "786"},
]


def test_a_dealers_row_with_an_area_holds_only_there_and_the_lowest_priority_wins():
	area = ["Austin", "Texas"]
	assert module.preferred_priority(DEALER_ROWS, "FixRight", "78704", area) == 1
	assert module.preferred_priority(DEALER_ROWS, "FixRight", "90210", []) is None
	assert module.preferred_priority(DEALER_ROWS, "Hill Country", "90210", area) == 1
	assert module.preferred_priority(DEALER_ROWS, "Bay Gym Techs", "78704", area) == 2
	assert module.preferred_priority(DEALER_ROWS, "Bay Gym Techs", "78612", area) == 1
	assert module.preferred_priority(DEALER_ROWS, "Nobody", "78704", area) is None


def row(name, preferred=None, area="", has_skills=0, nice=0, missing="", estimate=None):
	return {
		"supplier": name,
		"supplier_name": name,
		"preferred": preferred,
		"serves_area": area,
		"has_skills": has_skills,
		"nice_count": nice,
		"missing_skills": missing,
		"estimate": estimate,
	}


ROWS = [
	row("Near Cheap", area="787", estimate=100.0),
	row("Near Skilled", area="787", has_skills=1, estimate=300.0),
	row("Dealer Second", preferred=2, estimate=500.0),
	row("Dealer First", preferred=1, missing="T85 certified", estimate=900.0),
	row("Far", estimate=50.0),
]


def names(rows):
	return [found["supplier"] for found in rows]


def test_the_dealers_preferred_contractors_come_first_then_the_area_then_skills_then_price():
	kept, out = module.rank(ROWS)
	assert names(kept) == ["Dealer First", "Dealer Second", "Near Skilled", "Near Cheap", "Far"]
	assert out == []


def test_a_step_that_is_off_does_not_order_the_list():
	steps = module.RankingSteps(use_preferred=False, use_skills=False)
	kept, _ = module.rank(ROWS, steps)
	assert names(kept) == ["Near Cheap", "Near Skilled", "Far", "Dealer Second", "Dealer First"]
	kept, _ = module.rank(ROWS, module.RankingSteps(use_preferred=False, use_area=False, use_skills=False))
	assert names(kept) == ["Far", "Near Cheap", "Near Skilled", "Dealer Second", "Dealer First"]


def test_the_steps_leave_out_those_outside_the_area_without_a_must_have_or_above_the_price_limit():
	steps = module.RankingSteps(area_required=True, must_have_required=True, max_estimate=600)
	kept, out = module.rank(ROWS, steps)
	assert names(kept) == ["Dealer Second", "Near Skilled", "Near Cheap"]
	assert [(found["supplier"], found["left_out"]) for found in out] == [
		("Dealer First", module.LACKS_SKILLS),
		("Far", module.OUTSIDE_AREA),
	]
	assert module.left_out_reason(row("Pricey", area="787", estimate=601.0), steps) == module.ABOVE_PRICE
	assert module.left_out_reason(row("No Price", area="787"), steps) == ""


def test_a_step_that_is_off_leaves_no_one_out():
	steps = module.RankingSteps(use_area=False, area_required=True, use_skills=False, must_have_required=True)
	kept, out = module.rank(ROWS, steps)
	assert len(kept) == len(ROWS) and out == []

# License: MIT
"""The rule of the design's "Option 1": each Warranty Component lists its Items and Item Groups, as ERPNext's Pricing
Rule does, with Is Excluded; a listed Item wins over its group; an Item is in one component at most. The groups are the
prod copy's ("G - Motor parts", "H - Running belts and decks")."""

from types import SimpleNamespace

from hub_erp.service import component_rule as rule

MOTOR_PARTS = "G - Motor parts"
DECKS = "H - Running belts and decks"
ALL = "All Item Groups"


def item(component, item_code, is_excluded=0):
	return SimpleNamespace(component=component, item_code=item_code, is_excluded=is_excluded)


def group(component, item_group, is_excluded=0):
	return SimpleNamespace(component=component, item_group=item_group, is_excluded=is_excluded)


def test_a_part_whose_group_a_component_lists_is_in_that_component():
	assert rule.component_of("P-MOTOR", [MOTOR_PARTS, ALL], [], [group("Motor", MOTOR_PARTS)]) == "Motor"


def test_a_group_above_the_parts_own_group_counts():
	assert rule.component_of("P-MOTOR", [MOTOR_PARTS, ALL], [], [group("Frame", ALL)]) == "Frame"


def test_a_listed_item_wins_over_the_component_of_its_group():
	in_motor_by_group = [group("Motor", MOTOR_PARTS)]
	assert (
		rule.component_of("P-FAN", [MOTOR_PARTS, ALL], [item("Electronics", "P-FAN")], in_motor_by_group)
		== "Electronics"
	)


def test_an_excluded_item_is_not_in_the_component_of_its_group():
	rows = [item("Motor", "P-BRUSH", is_excluded=1)]
	assert rule.component_of("P-BRUSH", [MOTOR_PARTS, ALL], rows, [group("Motor", MOTOR_PARTS)]) is None


def test_an_excluded_group_takes_its_parts_out_of_a_component_that_lists_a_group_above_it():
	rows = [group("Frame", ALL), group("Frame", MOTOR_PARTS, is_excluded=1)]
	assert rule.component_of("P-MOTOR", [MOTOR_PARTS, ALL], [], rows) is None
	assert rule.component_of("P-TUBE", ["A - Tubes", ALL], [], rows) == "Frame"


def test_a_part_no_component_lists_is_in_none():
	assert (
		rule.component_of("P-SCREW", ["J - Screws and fasteners", ALL], [], [group("Motor", MOTOR_PARTS)])
		is None
	)


def test_an_item_two_components_list_clashes_and_names_the_other():
	assert rule.item_clash("Motor", [item("Motor", "P-FAN")], [item("Electronics", "P-FAN")]) == (
		"P-FAN",
		"Electronics",
	)


def test_an_excluded_row_lists_nothing_so_it_does_not_clash():
	assert (
		rule.item_clash("Motor", [item("Motor", "P-FAN", is_excluded=1)], [item("Electronics", "P-FAN")])
		is None
	)
	assert (
		rule.item_clash("Motor", [item("Motor", "P-FAN")], [item("Electronics", "P-FAN", is_excluded=1)])
		is None
	)


CHAINS = {MOTOR_PARTS: [MOTOR_PARTS, ALL], DECKS: [DECKS, ALL], ALL: [ALL]}


def test_a_group_two_components_list_clashes_and_names_the_other():
	assert rule.group_clash("Motor", [group("Motor", MOTOR_PARTS)], [group("Deck", MOTOR_PARTS)], CHAINS) == (
		MOTOR_PARTS,
		"Deck",
	)


def test_a_group_under_one_another_component_lists_clashes():
	assert rule.group_clash("Motor", [group("Motor", MOTOR_PARTS)], [group("Frame", ALL)], CHAINS) == (
		MOTOR_PARTS,
		"Frame",
	)
	assert rule.group_clash("Frame", [group("Frame", ALL)], [group("Motor", MOTOR_PARTS)], CHAINS) == (
		MOTOR_PARTS,
		"Motor",
	)


def test_a_group_the_other_component_excludes_does_not_clash():
	frame = [group("Frame", ALL), group("Frame", MOTOR_PARTS, is_excluded=1)]
	assert rule.group_clash("Motor", [group("Motor", MOTOR_PARTS)], frame, CHAINS) is None


def test_groups_side_by_side_do_not_clash():
	assert rule.group_clash("Motor", [group("Motor", MOTOR_PARTS)], [group("Deck", DECKS)], CHAINS) is None

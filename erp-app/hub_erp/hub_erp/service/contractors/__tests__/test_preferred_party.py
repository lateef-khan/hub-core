# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import assignment_rule
from hub_erp.service.contractors import rules as module
from hub_erp.service.contractors.ranking import RankingSteps

# The captain: "let every customer have preferred contractors". A visit uses its own customer's first when one of that
# customer's rows holds for the visit's area; else it falls back to the dealer of its unit.
ROWS = {
	"Bay Gym": [{"contractor": "FixRight", "priority": 1}],
	"East Gym": [{"contractor": "FixRight", "priority": 1, "territory": "East"}],
	"Austin Gym": [{"contractor": "FixRight", "priority": 1, "postal_code_prefixes": "7870"}],
	"Fitness Outlet": [{"contractor": "Hill Country"}],
}
CHAINS = {"West": ["West", "All Territories"], "Austin": ["Austin", "East", "All Territories"]}


class Visit(dict):
	__getattr__ = dict.get


@pytest.fixture(autouse=True)
def site():
	explorer = SimpleNamespace(
		preferred_rows=lambda party: ROWS.get(party, []),
		territory_chain=lambda territory: CHAINS.get(territory, [territory] if territory else []),
	)
	with (
		mock.patch.object(module, "explorer", explorer),
		mock.patch.object(module, "rule_for", return_value=None),
	):
		yield


def test_a_customer_with_preferred_contractors_ranks_them_first():
	assert module.preferred_party(Visit(customer="Bay Gym", dealer="Fitness Outlet"), "") == "Bay Gym"


def test_a_customer_with_none_falls_back_to_the_dealer_of_the_unit():
	assert (
		module.preferred_party(Visit(customer="Jane Alvarez", dealer="Fitness Outlet"), "")
		== "Fitness Outlet"
	)


def test_a_customer_with_none_and_a_unit_with_no_dealer_ranks_no_one_first():
	assert module.preferred_party(Visit(customer="Jane Alvarez", dealer=None), "") == ""


def test_a_visit_with_no_customer_uses_the_dealer():
	assert module.preferred_party(Visit(dealer="Fitness Outlet"), "") == "Fitness Outlet"


def test_a_customer_whose_rows_are_for_another_territory_falls_back_to_the_dealer():
	visit = Visit(customer="East Gym", dealer="Fitness Outlet", territory="West")
	assert module.preferred_party(visit, "") == "Fitness Outlet"


def test_a_customer_whose_row_holds_in_a_territory_above_the_visits_ranks_first():
	visit = Visit(customer="East Gym", dealer="Fitness Outlet", territory="Austin")
	assert module.preferred_party(visit, "") == "East Gym"


def test_a_customer_whose_row_holds_for_the_postal_code_ranks_first():
	visit = Visit(customer="Austin Gym", dealer="Fitness Outlet", territory="West")
	assert module.preferred_party(visit, "78704") == "Austin Gym"
	assert module.preferred_party(visit, "10001") == "Fitness Outlet"


def test_the_rules_postal_prefix_length_decides_whether_a_row_holds():
	# Cut to 3 characters, "78704" is "787", which the prefix "7870" does not match (ranking.postal_match).
	rule = assignment_rule.Rule(name="Short codes", steps=RankingSteps(postal_prefix_length=3))
	visit = Visit(customer="Austin Gym", dealer="Fitness Outlet")
	with mock.patch.object(module, "rule_for", return_value=rule):
		assert module.preferred_party(visit, "78704") == "Fitness Outlet"

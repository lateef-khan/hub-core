# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import rules as module

# The captain: "let every customer have preferred contractors". A visit uses its own customer's first; when that
# customer has none, it falls back to the dealer of its unit.
ROWS = {
	"Bay Gym": [{"contractor": "FixRight", "priority": 1}],
	"Fitness Outlet": [{"contractor": "Hill Country"}],
}


class Visit(dict):
	__getattr__ = dict.get


@pytest.fixture(autouse=True)
def preferred_rows():
	with mock.patch.object(
		module, "explorer", SimpleNamespace(preferred_rows=lambda party: ROWS.get(party, []))
	):
		yield


def test_a_customer_with_preferred_contractors_ranks_them_first():
	assert module.preferred_party(Visit(customer="Bay Gym", dealer="Fitness Outlet")) == "Bay Gym"


def test_a_customer_with_none_falls_back_to_the_dealer_of_the_unit():
	assert module.preferred_party(Visit(customer="Jane Alvarez", dealer="Fitness Outlet")) == "Fitness Outlet"


def test_a_customer_with_none_and_a_unit_with_no_dealer_ranks_no_one_first():
	assert module.preferred_party(Visit(customer="Jane Alvarez", dealer=None)) == ""


def test_a_visit_with_no_customer_uses_the_dealer():
	assert module.preferred_party(Visit(dealer="Fitness Outlet")) == "Fitness Outlet"

# License: MIT

from unittest import mock

import pytest

from hub_erp.service.dealers import settings as module

# Customer Groups as ERPNext's tree keeps them (lft, rgt): All > Dealers > (Online, Specialty); All > Retail.
TREE = {
	"All Customer Groups": (1, 10),
	"Dealers": (2, 7),
	"Online": (3, 4),
	"Specialty": (5, 6),
	"Retail": (8, 9),
}
GROUP_OF = {"Fitness Outlet": "Specialty", "Dealer Direct": "Dealers", "Jane Alvarez": "Retail"}


@pytest.fixture
def site():
	site = mock.Mock(setting="Dealers")
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_single_value.side_effect = lambda doctype, field: site.setting
		frappe.db.get_value.side_effect = lambda doctype, name, fields: (
			TREE.get(name) if doctype == "Customer Group" else GROUP_OF.get(name)
		)

		def under(doctype, filters, pluck):
			lft, rgt = filters["lft"][1], filters["rgt"][1]
			return [name for name, (left, right) in TREE.items() if left >= lft and right <= rgt]

		frappe.get_all.side_effect = under
		yield site


def test_the_dealer_group_is_the_one_named_in_support_settings(site):
	assert module.dealer_group() == "Dealers"
	site.setting = None
	assert module.dealer_group() == ""


@pytest.mark.parametrize("customer", ["Dealer Direct", "Fitness Outlet"])
def test_a_customer_in_the_dealer_group_or_a_group_under_it_is_a_dealer(site, customer):
	assert module.is_dealer(customer)


def test_a_customer_in_another_group_is_not_a_dealer(site):
	assert not module.is_dealer("Jane Alvarez")


def test_with_no_dealer_group_no_customer_is_a_dealer(site):
	site.setting = None
	assert not module.is_dealer("Dealer Direct")


def test_no_customer_is_not_a_dealer(site):
	assert not module.is_dealer(None)


def test_the_groups_under_a_group_are_the_group_and_every_group_below_it(site):
	assert sorted(module.groups_under("Dealers")) == ["Dealers", "Online", "Specialty"]


def test_a_group_the_tree_does_not_know_stands_alone(site):
	assert module.groups_under("Missing") == ["Missing"]

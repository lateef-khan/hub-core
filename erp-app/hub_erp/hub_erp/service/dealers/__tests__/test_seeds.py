# License: MIT

from unittest import mock

import pytest

from hub_erp.service.dealers import seeds as module


@pytest.fixture
def site():
	site = mock.Mock(saved=False, existing_group=False, roots=["All Customer Groups"])
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_value.side_effect = lambda *_a, **_k: "dealer_group" if site.saved else None
		frappe.db.exists.side_effect = lambda *_a: site.existing_group
		frappe.get_all.side_effect = lambda *_a, **_k: site.roots
		site.frappe = frappe
		yield site


def written(site):
	return [call.args[1:] for call in site.frappe.db.set_single_value.call_args_list]


def test_the_first_run_makes_the_dealers_group_under_the_root_and_names_it(site):
	assert module.seed_dealer_group() == ["dealer_group"]
	(group,) = [call.args[0] for call in site.frappe.get_doc.call_args_list]
	assert group == {
		"doctype": "Customer Group",
		"customer_group_name": "Dealers",
		"parent_customer_group": "All Customer Groups",
		"is_group": 1,
	}
	assert written(site) == [("dealer_group", "Dealers")]


def test_a_group_called_dealers_that_exists_is_named_and_not_made_again(site):
	site.existing_group = True
	assert module.seed_dealer_group() == ["dealer_group"]
	site.frappe.get_doc.assert_not_called()
	assert written(site) == [("dealer_group", "Dealers")]


def test_a_setting_that_was_saved_stays_as_the_company_left_it(site):
	site.saved = True
	assert module.seed_dealer_group() == []
	site.frappe.get_doc.assert_not_called()
	assert written(site) == []


def test_a_site_without_the_root_group_writes_nothing(site):
	site.roots = []
	assert module.seed_dealer_group() == []
	assert written(site) == []

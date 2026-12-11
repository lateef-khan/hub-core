# License: MIT

from unittest import mock

from hub_erp.search import boot, list_search, rules
from hub_erp.search.rule import SearchRule


def test_the_boot_holds_the_fewest_characters_of_each_rule_a_company_rule_too():
	bootinfo = {}
	with mock.patch.object(rules, "hook_functions", return_value=[lambda: [SearchRule("Bike", min_chars=3)]]):
		boot.extend_boot(bootinfo)

	assert bootinfo["hub_erp_search"]["min_chars"]["Bike"] == 3
	assert bootinfo["hub_erp_search"]["min_chars"]["Customer"] == 2


def test_the_boot_holds_the_lists_an_app_names_that_global_search_settings_turn_on_and_the_characters_it_asks_from():
	bootinfo = {}
	with (
		mock.patch.object(
			list_search, "get_doctypes_for_global_search", return_value=["Customer", "Sales Order", "Item"]
		),
		mock.patch.object(list_search.frappe, "get_hooks", return_value=["Customer", "Item", "Issue"]),
	):
		boot.extend_boot(bootinfo)

	assert bootinfo["hub_erp_search"]["lists"] == ["Customer", "Item"]
	assert bootinfo["hub_erp_search"]["list_min_chars"] == 3

# License: MIT

from unittest import mock

from hub_erp.search import rules
from hub_erp.search.rule import SearchRule


def test_a_company_app_adds_a_rule_and_replaces_one_of_hub_cores():
	bike = SearchRule("Bike", words=True)
	serial = SearchRule("Serial No", min_chars=3)
	with mock.patch.object(rules, "hook_functions", return_value=[lambda: [bike, serial]]) as hooks:
		found = rules.rules()

	hooks.assert_called_once_with("hub_erp_search_rules")
	assert found["Bike"] == bike
	assert found["Serial No"] == serial
	assert found["Customer"] is next(rule for rule in rules.HUB_CORE_RULES if rule.doctype == "Customer")


def test_the_last_installed_apps_rule_wins():
	first, last = SearchRule("Bike", min_chars=2), SearchRule("Bike", min_chars=4)
	with mock.patch.object(rules, "hook_functions", return_value=[lambda: [first], lambda: [last]]):
		assert rules.rule_of("Bike") == last


def test_a_request_gathers_the_company_apps_rules_once():
	bike = SearchRule("Bike", words=True)
	with mock.patch.object(rules, "hook_functions", return_value=[lambda: [bike]]) as hooks:
		rules.rule_of("Supplier")
		rules.rule_of("Item")

		assert rules.rule_of("Bike") == bike

	hooks.assert_called_once_with("hub_erp_search_rules")

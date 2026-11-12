# License: MIT

from unittest import mock

from hub_erp.search import boot, rules
from hub_erp.search.rule import SearchRule


def test_the_boot_holds_the_fewest_characters_of_each_rule_a_company_rule_too():
	bootinfo = {}
	with mock.patch.object(rules, "hook_functions", return_value=[lambda: [SearchRule("Bike", min_chars=3)]]):
		boot.extend_boot(bootinfo)

	assert bootinfo["hub_erp_search"]["min_chars"]["Bike"] == 3
	assert bootinfo["hub_erp_search"]["min_chars"]["Customer"] == 2

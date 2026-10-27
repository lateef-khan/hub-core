# License: MIT

from unittest import mock

from hub_erp.ordering import exclusions as module
from hub_erp.ordering.types.order_part import OrderPart


def part(item_code):
	return OrderPart(item_code, "Acme", "Shelf A", 60, 60, 0, False)


PARTS = [part("P1"), part("P2"), part("P3")]


def run(rules: list) -> set[str]:
	with mock.patch.object(module, "hook_functions", return_value=rules):
		return module.excluded_item_codes(PARTS)


def test_a_site_with_no_company_function_leaves_nothing_out():
	assert run([]) == set()


def test_a_function_gets_all_the_parts_in_one_call_and_names_the_codes_to_leave_out():
	rule = mock.Mock(return_value=["P2"])
	assert run([rule]) == {"P2"}
	rule.assert_called_once_with(PARTS)


def test_the_codes_of_several_functions_add_up():
	assert run([lambda _: {"P1"}, lambda _: ["P3"]]) == {"P1", "P3"}


def test_a_function_that_returns_nothing_leaves_nothing_out():
	assert run([lambda _: None]) == set()


def test_a_code_that_is_not_among_the_parts_is_ignored():
	assert run([lambda _: ["P2", "OTHER"]]) == {"P2"}


def test_the_hook_is_read_under_its_documented_name():
	with mock.patch.object(module, "hook_functions", return_value=[]) as found:
		module.excluded_item_codes(PARTS)
	found.assert_called_once_with("hub_erp_order_exclusions")

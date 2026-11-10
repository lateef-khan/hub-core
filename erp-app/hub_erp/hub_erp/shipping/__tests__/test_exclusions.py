# License: MIT

from unittest import mock

from hub_erp.shipping import exclusions as module


def run(rules: list) -> bool:
	with mock.patch.object(module, "hook_functions", return_value=rules):
		return module.left_out_of_queue("SO-1", mock.sentinel.state)


def test_a_site_with_no_company_function_leaves_nothing_out():
	assert run([]) is False


def test_an_order_is_left_out_when_any_function_says_so():
	assert run([lambda name, state: False, lambda name, state: True]) is True


def test_an_order_stays_when_no_function_says_so():
	assert run([lambda name, state: False, lambda name, state: None]) is False


def test_the_hook_is_read_under_its_documented_name():
	with mock.patch.object(module, "hook_functions", return_value=[]) as found:
		module.left_out_of_queue("SO-1", mock.sentinel.state)
	found.assert_called_once_with("hub_erp_ship_queue_exclusions")

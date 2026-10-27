# License: MIT

from unittest import mock

from hub_erp.ordering import exclusions as module
from hub_erp.ordering.types.order_part import OrderPart


def part(item_code):
	return OrderPart(item_code, "Acme", "Shelf A", 60, 60, 0, False)


PARTS = [part("P1"), part("P2"), part("P3")]


def run(hooks: dict[str, object]) -> set[str]:
	"""`hooks` maps a dotted path to the function it names."""
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_hooks.return_value = list(hooks)
		frappe.get_attr.side_effect = hooks.__getitem__
		return module.excluded_item_codes(PARTS)


def test_a_site_with_no_company_function_leaves_nothing_out():
	assert run({}) == set()


def test_a_function_gets_all_the_parts_in_one_call_and_names_the_codes_to_leave_out():
	rule = mock.Mock(return_value=["P2"])
	assert run({"app.rule": rule}) == {"P2"}
	rule.assert_called_once_with(PARTS)


def test_the_codes_of_several_functions_add_up():
	assert run({"app.one": lambda _: {"P1"}, "app.two": lambda _: ["P3"]}) == {"P1", "P3"}


def test_a_function_that_returns_nothing_leaves_nothing_out():
	assert run({"app.rule": lambda _: None}) == set()


def test_a_code_that_is_not_among_the_parts_is_ignored():
	assert run({"app.rule": lambda _: ["P2", "OTHER"]}) == {"P2"}


def test_the_hook_is_read_under_its_documented_name():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_hooks.return_value = []
		module.excluded_item_codes(PARTS)
	frappe.get_hooks.assert_called_once_with("hub_erp_order_exclusions")

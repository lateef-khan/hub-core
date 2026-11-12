# License: MIT
"""The layout menu groups an installed app lists in its hooks.py (`layout_menu_groups`). The client may only ask for a
DocType; the functions that answer come from the hooks, never from the client."""

from unittest import mock

import pytest

from hub_erp.layout_menu import groups as module


def group(label):
	return {"label": label, "layouts": [{"name": f"{label}: One", "label": "One"}]}


@pytest.fixture
def site():
	"""A site where one app lists a provider for Sales Order and two apps list one for Task, as `frappe.get_hooks` gathers a
	dict key: each DocType gets a list of every app's values."""
	providers = {"first.provider": lambda: [group("A")], "second.provider": lambda: [group("B")]}
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_hooks.return_value = {
			"Sales Order": ["first.provider"],
			"Task": ["first.provider", "second.provider"],
		}
		frappe.get_attr.side_effect = lambda path: providers[path]
		yield frappe


def test_a_listed_doctype_gets_the_groups_of_its_provider(site):
	assert module.layout_menu_groups("Sales Order") == [group("A")]
	site.get_hooks.assert_called_with("layout_menu_groups")
	site.has_permission.assert_called_once_with("Sales Order", throw=True)


def test_the_providers_of_two_apps_give_their_groups_in_install_order(site):
	assert module.layout_menu_groups("Task") == [group("A"), group("B")]


def test_a_doctype_no_app_lists_gets_no_groups_and_a_dotted_path_from_the_client_is_never_called(site):
	assert module.layout_menu_groups("ToDo") == []
	assert module.layout_menu_groups("first.provider") == []
	assert module.layout_menu_groups("os.system") == []
	site.get_attr.assert_not_called()


def test_a_user_who_cannot_read_the_doctype_gets_nothing_and_no_function_runs(site):
	site.has_permission.side_effect = PermissionError
	with pytest.raises(PermissionError):
		module.layout_menu_groups("Sales Order")

	site.get_attr.assert_not_called()


def test_the_boot_lists_the_doctypes_with_a_provider(site):
	boot = {}
	module.extend_boot(boot)
	assert boot == {"layout_menu_group_doctypes": ["Sales Order", "Task"]}

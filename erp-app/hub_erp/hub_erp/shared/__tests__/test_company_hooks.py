# License: MIT

from unittest import mock

import pytest

from hub_erp.shared import company_hooks
from hub_erp.shared.company_hooks import (
	hook_flag,
	hook_functions,
	hook_list,
	hook_map,
	hook_settings,
	hook_value,
)
from hub_erp.shared.types.setup_error import SetupError


@pytest.fixture
def hooks():
	"""The hooks of the installed apps, as `frappe.get_hooks` gives them: each key a list, in install order."""
	gathered = {}
	with mock.patch.object(company_hooks, "frappe") as frappe:
		frappe.get_hooks.side_effect = lambda key: gathered.get(key, [])
		yield gathered


def test_a_value_set_by_one_app_is_read(hooks):
	hooks["hub_erp_client_id"] = ["acme-hub"]
	assert hook_value("hub_erp_client_id") == "acme-hub"


def test_the_last_installed_app_wins_a_value(hooks):
	hooks["hub_erp_client_id"] = ["first-hub", "acme-hub"]
	assert hook_value("hub_erp_client_id") == "acme-hub"


@pytest.mark.parametrize("values", [[], [""]])
def test_a_value_no_app_sets_stops_and_names_the_key(hooks, values):
	hooks["hub_erp_client_id"] = values
	with pytest.raises(SetupError, match="Set hub_erp_client_id in the company app's hooks.py."):
		hook_value("hub_erp_client_id")


def test_a_list_is_every_apps_values_sorted_and_each_once(hooks):
	hooks["hub_erp_roles"] = ["Hub-Staff", "Support Team", "Hub-Admin", "Support Team"]
	assert hook_list("hub_erp_roles") == ["Hub-Admin", "Hub-Staff", "Support Team"]


def test_a_list_no_app_sets_stops_and_names_the_key(hooks):
	with pytest.raises(SetupError, match="Set hub_erp_roles in the company app's hooks.py."):
		hook_list("hub_erp_roles")


def test_a_flag_is_the_last_installed_apps_value(hooks):
	hooks["hub_erp_first_name_usernames"] = [True, False]
	assert hook_flag("hub_erp_first_name_usernames") is False


def test_a_flag_no_app_sets_is_off(hooks):
	assert hook_flag("hub_erp_first_name_usernames") is False


def test_functions_are_in_install_order_and_each_once(hooks):
	hooks["hub_erp_setup_steps"] = ["acme.b.run", "acme.a.run", "acme.b.run"]
	with mock.patch.object(company_hooks.frappe, "get_attr", side_effect=lambda path: f"<{path}>"):
		assert hook_functions("hub_erp_setup_steps") == ["<acme.b.run>", "<acme.a.run>"]


def test_no_functions_when_no_app_names_any(hooks):
	assert hook_functions("hub_erp_setup_steps") == []


def test_settings_take_each_fields_last_installed_apps_value(hooks):
	# The framework gathers a dict key field by field: {"currency": "EUR"} then {"currency": "USD", ...}.
	hooks["hub_erp_company"] = {"currency": ["EUR", "USD"], "country": ["United States"]}
	assert hook_settings("hub_erp_company") == {"currency": "USD", "country": "United States"}


def test_settings_no_app_sets_are_empty(hooks):
	assert hook_settings("hub_erp_company") == {}


def test_a_map_joins_every_apps_lists_sorted_and_each_once(hooks):
	hooks["hub_erp_module_access"] = {"Sales User": ["Selling", "CRM", "Selling"], "AI-Staff": []}
	assert hook_map("hub_erp_module_access") == {"Sales User": ["CRM", "Selling"], "AI-Staff": []}


def test_a_map_no_app_sets_is_empty(hooks):
	assert hook_map("hub_erp_module_access") == {}

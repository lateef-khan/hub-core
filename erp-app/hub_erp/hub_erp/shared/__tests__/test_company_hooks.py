# License: MIT

from unittest import mock

import pytest

from hub_erp.shared import company_hooks
from hub_erp.shared.company_hooks import hook_list, hook_value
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

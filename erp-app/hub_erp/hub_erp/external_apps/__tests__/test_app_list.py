# License: MIT
"""The list comes from `hub_erp_external_apps` in the company app's hooks.py."""

from unittest import mock

import pytest

from hub_erp.external_apps import app_list
from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.shared.types.setup_error import SetupError

DESK = {
	"app_id": "desk",
	"title": "Desk",
	"logo": "/assets/acme_custom/images/app_drawer/desk.svg",
	"url": "{hub_url}/signin?returnUrl=/v1/hub/desk/open",
	"roles": ["Support Team"],
}
CHAT = {"app_id": "chat", "title": "Chat", "url": "{hub_url}/signin?returnUrl=/chat/", "roles": ["AI-Staff"]}


def _load(gathered):
	with mock.patch.object(app_list, "frappe") as frappe:
		frappe.get_hooks.return_value = gathered
		apps = app_list.load_external_apps()
	frappe.get_hooks.assert_called_once_with("hub_erp_external_apps")
	return apps


def test_each_entry_becomes_an_app_in_the_order_frappe_gathered_them():
	assert _load([DESK, CHAT]) == [
		ExternalApp(
			app_id="desk",
			title="Desk",
			logo="/assets/acme_custom/images/app_drawer/desk.svg",
			url="{hub_url}/signin?returnUrl=/v1/hub/desk/open",
			roles=("Support Team",),
		),
		ExternalApp(
			app_id="chat", title="Chat", logo="", url="{hub_url}/signin?returnUrl=/chat/", roles=("AI-Staff",)
		),
	]


def test_no_app_sets_the_key_so_the_list_is_empty():
	assert _load([]) == []


def test_an_entry_with_no_roles_is_for_administrator_only():
	[app] = _load([{key: value for key, value in CHAT.items() if key != "roles"}])
	assert app.roles == ()


def test_a_none_field_is_not_set_so_none_roles_is_administrator_only_and_none_logo_is_no_logo():
	[app] = _load([{**CHAT, "roles": None, "logo": None}])
	assert app.roles == ()
	assert app.logo == ""


def test_a_field_the_entry_should_not_have_is_refused_with_the_fields_it_may_have():
	with pytest.raises(AppListError, match="has label. Its fields are app_id, title, logo, url, roles"):
		_load([{**CHAT, "label": "Chat"}])


def test_roles_given_as_one_string_are_refused():
	with pytest.raises(AppListError, match="roles of 'chat' .* must be a list"):
		_load([{**CHAT, "roles": "AI-Staff"}])


def test_an_entry_that_is_not_a_dict_is_refused():
	with pytest.raises(AppListError, match="must be a dict"):
		_load(["desk"])


def test_the_list_gets_the_drawers_checks_and_stops_setup_in_words():
	with pytest.raises(SetupError, match="'chat' is in the list twice"):
		_load([CHAT, CHAT])
	with pytest.raises(SetupError, match="'desk' has no URL"):
		_load([{**DESK, "url": ""}])


def test_a_field_that_is_not_text_is_refused():
	with pytest.raises(
		AppListError, match="The title of 'chat' in hub_erp_external_apps must be text, not 5"
	):
		_load([{**CHAT, "title": 5}])

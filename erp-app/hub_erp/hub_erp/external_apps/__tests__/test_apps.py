# License: MIT

from unittest import mock

import pytest

from hub_erp.external_apps import apps
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.external_apps.types.site_urls import SiteUrls

URLS = SiteUrls(hub_url="https://hub.example.com", desk_url="https://desk.example.com")
# A company's list: Desk for its support team, its AI chat for its five agent levels.
DESK = ExternalApp(
	app_id="desk",
	title="Desk",
	logo="/assets/acme_custom/images/app_drawer/desk.svg",
	url="{hub_url}/signin?returnUrl=/v1/hub/desk/open",
	roles=("Support Team",),
)
ACME_AI = ExternalApp(
	app_id="acme-ai",
	title="Acme AI",
	logo="/assets/acme_custom/images/app_drawer/acme_ai.svg",
	url="{hub_url}/signin?returnUrl=/chat/",
	roles=("AI-Admin", "AI-Manager", "AI-Staff", "AI-Dealer", "AI-Guest"),
)
EXTERNAL_APPS = (DESK, ACME_AI)
SUPPORT = ["Desk User", "Support Team"]
AI_STAFF = ["AI-Staff"]
SALES = ["Sales User"]


def _ids(shown):
	return [app.app_id for app in shown]


def test_a_support_team_user_sees_desk_and_not_the_ai_chat():
	assert _ids(apps.visible_apps(list(EXTERNAL_APPS), URLS, "a@example.com", SUPPORT)) == ["desk"]


@pytest.mark.parametrize("role", ["AI-Admin", "AI-Manager", "AI-Staff", "AI-Dealer", "AI-Guest"])
def test_each_ai_level_sees_the_ai_chat_and_not_desk(role):
	assert _ids(apps.visible_apps(list(EXTERNAL_APPS), URLS, "a@example.com", [role])) == ["acme-ai"]


def test_a_user_with_both_kinds_of_role_sees_both_in_list_order():
	roles = SUPPORT + AI_STAFF
	assert _ids(apps.visible_apps(list(EXTERNAL_APPS), URLS, "a@example.com", roles)) == ["desk", "acme-ai"]


def test_a_user_with_neither_sees_no_external_app():
	assert apps.visible_apps(list(EXTERNAL_APPS), URLS, "a@example.com", SALES) == []


def test_administrator_sees_every_external_app():
	assert _ids(apps.visible_apps(list(EXTERNAL_APPS), URLS, "Administrator", [])) == ["desk", "acme-ai"]


def test_no_external_tile_shows_while_hub_url_is_not_set():
	no_hub = SiteUrls(hub_url="", desk_url="")
	assert apps.visible_apps(list(EXTERNAL_APPS), no_hub, "Administrator", []) == []


def test_a_boot_entry_has_the_shape_of_frappes_own_with_no_dock_and_no_desk_route():
	[entry] = apps.boot_entries([ACME_AI])
	assert entry == {
		"on_apps_screen": True,
		"sequence_id": 500,
		"app_name": "external_acme-ai",
		"app_title": "Acme AI",
		"app_route": "/desk/external-app/acme-ai",
		"desk_route": "",
		"app_logo_url": "/assets/acme_custom/images/app_drawer/acme_ai.svg",
		"dock": [],
	}


def test_a_get_apps_entry_has_the_shape_of_get_apps():
	[entry] = apps.get_apps_entries([DESK])
	assert entry == {
		"name": "external_desk",
		"title": "Desk",
		"logo": "/assets/acme_custom/images/app_drawer/desk.svg",
		"route": "/desk/external-app/desk",
	}


@pytest.fixture
def site():
	"""The record holds the tracked list; the site config has both addresses; the user is a parameter."""
	with (
		mock.patch.object(apps, "frappe") as frappe,
		mock.patch.object(apps, "read_apps", return_value=list(EXTERNAL_APPS)),
	):
		frappe.conf = {"hub_url": URLS.hub_url, "desk_url": URLS.desk_url}
		frappe.PermissionError = PermissionError
		frappe.throw.side_effect = lambda message, exc: (_ for _ in ()).throw(exc(message))

		def sign_in(user, roles):
			frappe.session.user = user
			frappe.get_roles.return_value = roles
			return frappe

		yield sign_in


def test_get_external_app_gives_the_title_and_the_resolved_frame_address(site):
	site("a@example.com", AI_STAFF)
	assert apps.get_external_app("acme-ai") == {
		"title": "Acme AI",
		"url": "https://hub.example.com/signin?returnUrl=/chat/",
	}


def test_get_external_app_opens_desk_through_signin_to_the_open_route(site):
	site("a@example.com", SUPPORT)
	assert apps.get_external_app("desk")["url"] == (
		"https://hub.example.com/signin?returnUrl=/v1/hub/desk/open"
	)


def test_get_external_app_refuses_a_user_without_a_role_with_permission_error(site):
	site("a@example.com", SALES)
	with pytest.raises(PermissionError, match="do not have access"):
		apps.get_external_app("acme-ai")


def test_get_external_app_refuses_an_unknown_app_the_same_way(site):
	site("Administrator", [])
	with pytest.raises(PermissionError, match="do not have access"):
		apps.get_external_app("nothing")


def test_get_external_app_refuses_while_hub_url_is_not_set(site):
	frappe = site("Administrator", [])
	frappe.conf = {}
	with pytest.raises(PermissionError):
		apps.get_external_app("desk")


def test_the_boot_gets_the_entries_after_the_apps_it_has_and_the_sign_out_pages(site):
	site("a@example.com", SUPPORT + AI_STAFF)
	bootinfo = {"app_data": [{"app_name": "erpnext"}]}
	apps.extend_boot(bootinfo)
	assert [entry["app_name"] for entry in bootinfo["app_data"]] == [
		"erpnext",
		"external_desk",
		"external_acme-ai",
	]
	assert bootinfo["external_apps_sign_out"] == [
		"https://hub.example.com/desk/sign-out-chat",
		"https://desk.example.com/hub/sign-out",
	]


def test_a_user_with_no_role_gets_no_entry_but_the_sign_out_pages_stay(site):
	site("a@example.com", SALES)
	bootinfo = {}
	apps.extend_boot(bootinfo)
	assert bootinfo["app_data"] == []
	assert len(bootinfo["external_apps_sign_out"]) == 2

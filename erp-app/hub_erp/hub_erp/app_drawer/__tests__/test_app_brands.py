# License: MIT

from unittest import mock

from hub_erp.app_drawer import app_brands
from hub_erp.app_drawer.app_brands import brand_app_data, brand_apps, extend_boot

ERP_LOGO = "/assets/hub_erp/images/app_drawer/erp.svg"
CRM_LOGO = "/assets/hub_erp/images/app_drawer/crm.svg"

ERPNEXT_ENTRY = {
	"name": "erpnext",
	"logo": "/assets/erpnext/images/erpnext-logo.svg",
	"title": "ERPNext",
	"route": "/desk/home",
	"setup_wizard_text": "Let's give your business a home.",
}
CRM_ENTRY = {"name": "crm", "logo": "/assets/crm/images/logo.svg", "title": "CRM", "route": "/crm"}
FRAMEWORK_ENTRY = {
	"name": "frappe",
	"logo": "/assets/frappe/images/frappe-framework-logo.svg",
	"title": "Framework",
	"route": "/desk",
}


def test_erpnext_is_named_erp_and_crm_keeps_its_name_with_the_hub_icons():
	erp, crm = brand_apps([ERPNEXT_ENTRY, CRM_ENTRY])
	assert (erp["title"], erp["logo"]) == ("ERP", ERP_LOGO)
	assert (crm["title"], crm["logo"]) == ("CRM", CRM_LOGO)


def test_the_route_and_the_other_keys_of_a_branded_entry_are_not_touched():
	erp = brand_apps([ERPNEXT_ENTRY])[0]
	assert {k: v for k, v in erp.items() if k not in ("title", "logo")} == {
		"name": "erpnext",
		"route": "/desk/home",
		"setup_wizard_text": "Let's give your business a home.",
	}


def test_an_app_that_is_not_mapped_keeps_its_own_entry():
	assert brand_apps([FRAMEWORK_ENTRY]) == [FRAMEWORK_ENTRY]


def test_branding_does_not_change_the_list_frappe_cached_for_the_request():
	apps = [dict(ERPNEXT_ENTRY)]
	brand_apps(apps)
	assert apps == [ERPNEXT_ENTRY]


def test_the_boot_app_data_is_branded_by_app_name_and_keeps_its_route_and_dock():
	erpnext = {
		"app_name": "erpnext",
		"app_title": "ERPNext",
		"app_logo_url": "/assets/erpnext/images/erpnext-logo.svg",
		"app_route": "/desk/home",
		"on_apps_screen": True,
		"dock": [{"link_to": "Home"}],
	}
	framework = {"app_name": "frappe", "app_title": "Framework", "app_logo_url": ["/a.svg"], "dock": []}
	branded, untouched = brand_app_data([erpnext, framework])
	assert branded == {**erpnext, "app_title": "ERP", "app_logo_url": ERP_LOGO}
	assert untouched == framework


def test_the_boot_hook_brands_the_app_data_it_is_given():
	bootinfo = {"app_data": [{"app_name": "crm", "app_title": "CRM", "app_logo_url": "/x.svg"}]}
	extend_boot(bootinfo)
	assert bootinfo["app_data"][0]["app_logo_url"] == CRM_LOGO


def test_get_apps_is_frappes_list_branded_then_the_company_apps_entries_in_order():
	desk = {"name": "external_desk", "title": "Desk", "logo": "/d.svg", "route": "/desk/external-app/desk"}
	chat = {"name": "external_chat", "title": "Chat", "logo": "/c.svg", "route": "/desk/external-app/chat"}
	with (
		mock.patch.object(app_brands, "get_apps", return_value=[ERPNEXT_ENTRY, FRAMEWORK_ENTRY]),
		mock.patch.object(
			app_brands, "hook_functions", return_value=[lambda: [desk], lambda: [chat]]
		) as hooks,
	):
		apps = app_brands.get_branded_apps()
	hooks.assert_called_once_with("hub_erp_app_drawer_entries")
	assert [app["title"] for app in apps] == ["ERP", "Framework", "Desk", "Chat"]


def test_get_apps_with_no_company_entries_is_frappes_list_branded():
	with (
		mock.patch.object(app_brands, "get_apps", return_value=[CRM_ENTRY]),
		mock.patch.object(app_brands, "hook_functions", return_value=[]),
	):
		assert app_brands.get_branded_apps() == brand_apps([CRM_ENTRY])

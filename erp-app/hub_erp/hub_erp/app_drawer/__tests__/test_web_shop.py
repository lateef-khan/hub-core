# License: MIT

from unittest import mock

from hub_erp.app_drawer import app_brands, web_shop


def test_the_tile_shows_for_a_desk_user_when_webshop_is_installed():
	assert web_shop.is_shown(["frappe", "erpnext", "webshop"], "System User")


def test_the_tile_is_hidden_when_webshop_is_not_installed():
	assert not web_shop.is_shown(["frappe", "erpnext"], "System User")


def test_the_tile_is_hidden_from_a_website_user():
	assert not web_shop.is_shown(["frappe", "webshop"], "Website User")


def test_both_entries_point_to_the_all_products_page_with_the_lucide_bag():
	for route in (web_shop.boot_entry()["app_route"], web_shop.get_apps_entry()["route"]):
		assert route == "/all-products"
	assert web_shop.get_apps_entry()["logo"] == "/assets/hub_erp/images/app_drawer/web-shop.svg"


def test_the_boot_hook_adds_the_tile_after_the_branded_apps():
	bootinfo = {"app_data": [{"app_name": "crm", "app_title": "CRM", "app_logo_url": "/x.svg"}]}
	with mock.patch.object(web_shop, "_shown_now", return_value=True):
		app_brands.extend_boot(bootinfo)
	assert [a["app_name"] for a in bootinfo["app_data"]] == ["crm", "web_shop"]


def test_get_apps_adds_no_tile_when_it_is_hidden():
	with (
		mock.patch.object(app_brands, "get_apps", return_value=[]),
		mock.patch.object(app_brands, "external_app_entries", return_value=[]),
		mock.patch.object(web_shop, "_shown_now", return_value=False),
	):
		assert app_brands.get_branded_apps() == []

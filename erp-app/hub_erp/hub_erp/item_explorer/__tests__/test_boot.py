# License: MIT

from unittest import mock

from hub_erp.item_explorer import boot


def run_boot(hooks: dict) -> dict:
	bootinfo = {}
	with mock.patch("frappe.get_hooks", side_effect=lambda key: hooks.get(key, [])):
		boot.extend_boot(bootinfo)
	return bootinfo["hub_erp_item_explorer"]


def test_the_open_item_button_is_shown_when_no_app_sets_the_key():
	assert run_boot({}) == {"open_item": True}


def test_the_open_item_button_is_hidden_when_the_company_app_sets_the_key():
	assert run_boot({"hub_erp_hide_drawing_open_item": [True]}) == {"open_item": False}

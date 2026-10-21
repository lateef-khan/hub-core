# License: MIT

import json
from unittest import mock

import pytest

from hub_erp.shop import app_order as module


@pytest.mark.parametrize(
	("installed", "wanted"),
	[
		(
			["frappe", "erpnext", "hub_erp", "payments", "webshop"],
			["frappe", "erpnext", "payments", "webshop", "hub_erp"],
		),
		(
			["frappe", "erpnext", "hub_erp", "crm", "webshop", "payments", "acme"],
			["frappe", "erpnext", "payments", "webshop", "hub_erp", "crm", "acme"],
		),
		(
			["frappe", "erpnext", "payments", "webshop", "hub_erp", "acme"],
			["frappe", "erpnext", "payments", "webshop", "hub_erp", "acme"],
		),
		(["frappe", "erpnext", "hub_erp"], ["frappe", "erpnext", "hub_erp"]),
	],
)
def test_the_shop_apps_come_just_before_hub_erp_and_the_other_apps_keep_their_order(installed, wanted):
	assert module.apps_with_shop_first(installed) == wanted


def test_a_site_with_the_wrong_order_gets_the_new_order_written():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp", "payments", "webshop"]

		assert module.apply_shop_app_order() is True

	name, value = frappe.db.set_global.call_args.args
	assert name == "installed_apps"
	assert json.loads(value) == ["frappe", "erpnext", "payments", "webshop", "hub_erp"]


def test_a_site_with_the_right_order_is_left_alone():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "payments", "webshop", "hub_erp"]

		assert module.apply_shop_app_order() is False

	frappe.db.set_global.assert_not_called()

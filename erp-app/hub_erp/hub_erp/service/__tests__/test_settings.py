# License: MIT

from unittest import mock

import pytest

from hub_erp.access import choices
from hub_erp.access.types.role_choice import RoleChoice
from hub_erp.service import settings as module


@pytest.fixture
def frappe():
	with mock.patch.object(module, "frappe") as frappe:
		yield frappe


def test_the_warranty_starts_on_the_delivery_date_until_a_user_says_otherwise(frappe):
	frappe.db.get_single_value.return_value = None
	assert module.warranty_starts_on() == "Delivery date"
	frappe.db.get_single_value.return_value = "Invoice date"
	assert module.warranty_starts_on() == "Invoice date"


def test_the_defaults_go_in_where_nobody_has_saved_the_setting(frappe):
	frappe.db.get_value.return_value = None
	assert module.apply_defaults() == ["warranty_starts_on", "track_service_level_agreement"]
	assert frappe.db.set_single_value.call_args_list == [
		mock.call("Support Settings", "warranty_starts_on", "Delivery date"),
		mock.call("Support Settings", "track_service_level_agreement", 1),
	]


def test_a_saved_setting_is_never_overwritten_and_the_sla_switch_stays_as_the_user_left_it(frappe):
	frappe.db.get_value.return_value = "warranty_starts_on"
	assert module.apply_defaults() == []
	frappe.db.set_single_value.assert_not_called()


@pytest.mark.parametrize(
	("setting", "approver"),
	[
		pytest.param("Quality Manager", "Quality Manager", id="Support Settings names a role"),
		pytest.param(" ", "Service Lead", id="Support Settings names none: the company app's row"),
	],
)
def test_the_approver_is_the_setting_else_the_company_apps_role(frappe, setting, approver):
	frappe.db.get_single_value.return_value = setting
	with mock.patch.object(
		choices, "hook_functions", return_value=[lambda: [RoleChoice("warranty_approver", ("Service Lead",))]]
	):
		assert module.approver_role() == approver

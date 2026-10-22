# License: MIT

from unittest import mock

import pytest

from hub_erp.shop.guest import settings as module


@pytest.fixture
def singles():
	"""Webshop Settings as the database holds it: the shop is on, and no guest field has ever been saved."""
	values = {("Webshop Settings", "enabled"): 1}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "cint", side_effect=lambda value: int(value or 0)),
	):
		frappe.db.get_single_value.side_effect = lambda doctype, field: values.get((doctype, field))
		yield values


def test_guest_checkout_is_on_when_nobody_has_saved_the_field(singles):
	assert module.guest_checkout_enabled() is True


def test_a_saved_zero_turns_guest_checkout_off(singles):
	singles[("Webshop Settings", "hub_erp_guest_checkout")] = 0

	assert module.guest_checkout_enabled() is False


def test_a_saved_one_keeps_guest_checkout_on(singles):
	singles[("Webshop Settings", "hub_erp_guest_checkout")] = 1

	assert module.guest_checkout_enabled() is True


def test_guest_checkout_is_off_when_the_shop_is_off(singles):
	singles[("Webshop Settings", "enabled")] = 0

	assert module.guest_checkout_enabled() is False


def test_the_order_link_works_60_days_until_the_field_says_otherwise(singles):
	assert module.order_link_days() == 60

	singles[("Webshop Settings", "hub_erp_guest_order_link_days")] = 14

	assert module.order_link_days() == 14


def test_no_guest_customer_group_is_none_so_webshops_default_stays(singles):
	assert module.guest_customer_group() is None

	singles[("Webshop Settings", "hub_erp_guest_customer_group")] = "Guests"

	assert module.guest_customer_group() == "Guests"


def test_the_defaults_fill_only_what_nobody_has_saved(singles):
	saved = {"hub_erp_guest_checkout"}
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_value.side_effect = lambda doctype, filters, field, order_by: (
			field if filters["field"] in saved else None
		)

		assert module.apply_defaults() == ["hub_erp_guest_order_link_days"]

		frappe.db.set_single_value.assert_called_once_with(
			"Webshop Settings", "hub_erp_guest_order_link_days", 60
		)


def test_the_defaults_write_both_on_a_site_that_has_never_saved_them(singles):
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_value.return_value = None

		assert module.apply_defaults() == ["hub_erp_guest_checkout", "hub_erp_guest_order_link_days"]
		assert [call.args for call in frappe.db.set_single_value.call_args_list] == [
			("Webshop Settings", "hub_erp_guest_checkout", 1),
			("Webshop Settings", "hub_erp_guest_order_link_days", 60),
		]

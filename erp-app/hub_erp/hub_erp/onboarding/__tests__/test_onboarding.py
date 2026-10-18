# License: MIT

from unittest import mock

from hub_erp.onboarding import onboarding


def test_onboarding_that_is_on_is_turned_off():
	with mock.patch.object(onboarding, "frappe") as frappe:
		frappe.db.get_single_value.return_value = 1

		assert onboarding.turn_off_onboarding() is True

	frappe.db.get_single_value.assert_called_once_with("System Settings", "enable_onboarding")
	frappe.db.set_single_value.assert_called_once_with("System Settings", "enable_onboarding", 0)


def test_onboarding_that_is_off_already_is_left_alone():
	with mock.patch.object(onboarding, "frappe") as frappe:
		frappe.db.get_single_value.return_value = 0

		assert onboarding.turn_off_onboarding() is False

	frappe.db.set_single_value.assert_not_called()

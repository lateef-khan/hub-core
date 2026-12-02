# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop import defaults as module


class Site:
	"""The three Single DocTypes the defaults write, with the framework's own values, and the site defaults table."""

	def __init__(self, menu):
		self.singles = {
			"Portal Settings": {"default_role": None},
			"Website Settings": {"disable_signup": 1},
			"System Settings": {"login_with_email_link": 0},
		}
		self.site_defaults = {}
		self.portal = SimpleNamespace(
			menu=menu, get=lambda field: getattr(self.portal, field), save=mock.Mock()
		)

	def get_single_value(self, doctype, field):
		return self.singles[doctype][field]

	def set_single_value(self, doctype, field, value):
		self.singles[doctype][field] = value

	def get_default(self, key):
		return self.site_defaults.get(key)

	def set_default(self, key, value):
		self.site_defaults[key] = value


def row(reference_doctype, enabled=1):
	return SimpleNamespace(reference_doctype=reference_doctype, enabled=enabled)


@pytest.fixture
def site():
	menu = [
		row(name)
		for name in ("Project", "Sales Order", "Quotation", "Issue", "Timesheet", "Material Request")
	]
	menu += [row("Sales Invoice"), row("Delivery Note"), row("Address"), row("Purchase Order")]
	state = Site(menu)
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db = state
		frappe.get_single.return_value = state.portal
		yield state


def enabled(site):
	return {row.reference_doctype for row in site.portal.menu if row.enabled}


def test_the_shop_settings_are_written(site):
	module.apply_shop_defaults()

	assert site.singles == {
		"Portal Settings": {"default_role": "Customer"},
		"Website Settings": {"disable_signup": 0},
		"System Settings": {"login_with_email_link": 1},
	}


def test_the_portal_menu_keeps_orders_invoices_shipments_addresses_and_the_supplier_rows(site):
	module.apply_shop_defaults()

	assert enabled(site) == {"Sales Order", "Sales Invoice", "Delivery Note", "Address", "Purchase Order"}
	site.portal.save.assert_called_once_with()


def test_a_second_run_writes_nothing(site):
	module.apply_shop_defaults()
	site.portal.save.reset_mock()

	assert module.apply_shop_defaults() == []
	site.portal.save.assert_not_called()


def test_what_staff_change_after_the_first_run_stays(site):
	module.apply_shop_defaults()
	site.singles["Website Settings"]["disable_signup"] = 1
	site.singles["Portal Settings"]["default_role"] = "Website User"
	site.portal.menu[0].enabled = 1

	module.apply_shop_defaults()

	assert site.singles["Website Settings"]["disable_signup"] == 1
	assert site.singles["Portal Settings"]["default_role"] == "Website User"
	assert "Project" in enabled(site)


def test_a_default_role_staff_chose_before_the_first_run_stays(site):
	site.singles["Portal Settings"]["default_role"] = "Website User"

	module.apply_shop_defaults()

	assert site.singles["Portal Settings"]["default_role"] == "Website User"


def test_a_menu_with_no_rows_yet_is_slimmed_by_a_later_run(site):
	"""The framework fills the portal menu in its migrate step, after an install."""
	rows = site.portal.menu[:]
	site.portal.menu = []
	module.apply_shop_defaults()

	site.portal.menu = rows
	module.apply_shop_defaults()

	assert "Project" not in enabled(site)

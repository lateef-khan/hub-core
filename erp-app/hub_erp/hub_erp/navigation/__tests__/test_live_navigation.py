# License: MIT
"""Checks of the Hub ERP menus on a real ERP site: each screen is a row in the ERP sidebar that holds that
kind of work, the module has no sidebar of its own, and a second run changes nothing.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.navigation.__tests__.test_live_navigation
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.boot import get_module_sidebars
from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_site_sidebar_layer
from frappe.tests import IntegrationTestCase

from hub_erp.navigation.apply import apply_navigation
from hub_erp.navigation.placements import PLACEMENTS


class TestHubErpMenus(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		apply_navigation()

	def test_the_module_is_one_and_has_no_sidebar_of_its_own(self):
		modules = frappe.get_all("Module Def", filters={"app_name": "hub_erp"}, pluck="name")
		self.assertEqual(modules, ["Hub ERP"])
		self.assertNotIn("Hub ERP", get_module_sidebars())

	def test_each_screen_is_in_the_sidebar_that_holds_that_kind_of_work(self):
		for module, placements in PLACEMENTS.items():
			shown = {(row["link_type"], row["link_to"]) for row in get_site_sidebar_layer(module)}
			for placement in placements:
				for row in placement.rows:
					self.assertIn((row.link_type, row.link_to), shown, f"{row.label} is not in {module}")

	def test_a_second_run_adds_nothing(self):
		self.assertEqual(apply_navigation(), [])

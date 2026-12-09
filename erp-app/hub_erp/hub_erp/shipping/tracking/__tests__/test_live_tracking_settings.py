# License: MIT
"""Checks of the Service list of Tracking Settings on a real site: after install and migrate, the list is the
providers the installed apps list, and a row with a name not in it is refused on save.

They need a bench, so they are skipped where the framework is not installed. On a bench or a test site
(`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.shipping.tracking.__tests__.test_live_tracking_settings

Everything the tests make is rolled back at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase


class TestTrackingSettingsLive(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_the_service_list_is_the_listed_providers(self):
		options = frappe.get_meta("Tracking Service").get_field("service").options

		self.assertEqual(options.split("\n"), ["EasyPost", "FedEx"])

	def test_a_service_not_in_the_list_is_refused_on_save(self):
		doc = frappe.get_single("Tracking Settings")
		doc.set("tracking_services", [{"service": "Not A Provider", "api_key": "a-key"}])

		with self.assertRaises(frappe.ValidationError):
			doc.save()

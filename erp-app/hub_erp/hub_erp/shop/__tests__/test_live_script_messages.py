# License: MIT
"""Checks, on a real ERPNext site, that a Translation reaches the strings of the shop's scripts on a public page.

They need a bench, so they are skipped where Frappe is not installed. On a bench or a test site
(`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.shop.__tests__.test_live_script_messages

Each Translation is made here, in the test, and rolled back at the end. The shop's filter script asks `__()` for
"Fits {0} finished goods", so a Translation of that text must come back on the page the visitor opens.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.tests import IntegrationTestCase
from frappe.translate import clear_cache
from frappe.utils import set_request
from frappe.website.serve import get_response

from hub_erp.shop import script_messages as module

SOURCE = "Fits {0} finished goods"


def translate(language, text):
	frappe.get_doc(
		{"doctype": "Translation", "language": language, "source_text": SOURCE, "translated_text": text}
	).insert()


def shop_script(language=None):
	"""The text of `/shop_script_messages.js`, as a visitor who is not signed in gets it."""
	frappe.set_user("Guest")
	headers = {"Accept-Language": language} if language else {}
	set_request(path="/shop_script_messages.js", headers=headers)
	response = get_response("shop_script_messages.js")
	return response.status_code, response.get_data(as_text=True)


class TestScriptMessagesLive(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(clear_cache)
		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_the_script_strings_include_the_shop_filters_own(self):
		self.assertIn((SOURCE, None), module.script_strings())

	def test_a_translation_of_a_script_string_is_sent(self):
		translate("en", "Fits {0} machines")
		clear_cache()
		frappe.local.lang = "en"
		self.assertEqual(module.translated_script_strings()[SOURCE], "Fits {0} machines")

	def test_the_visitors_language_picks_which_translation_it_is(self):
		translate("en", "Fits {0} machines")
		translate("de", "Passt zu {0} Geräten")
		clear_cache()
		frappe.local.lang = "de"
		self.assertEqual(module.translated_script_strings()[SOURCE], "Passt zu {0} Geräten")

	def test_a_guest_gets_the_translation_in_the_script_the_pages_load(self):
		translate("en", "Fits {0} machines")
		clear_cache()
		status, script = shop_script()
		self.assertEqual(status, 200)
		self.assertIn('{"Fits {0} finished goods": "Fits {0} machines"}', script)

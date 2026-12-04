# License: MIT
"""Checks of the shop's list indexes (`indexes.py`) on a real ERP site with Webshop. They need a bench, so they are
skipped where the framework is not installed. On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.shop.__tests__.test_live_indexes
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

from hub_erp.shop import indexes


class TestShopIndexesLive(IntegrationTestCase):
	def test_the_indexes_are_there_after_a_run_and_a_second_run_makes_none(self):
		indexes.apply_shop_indexes()

		for doctype, (name, _) in indexes.INDEXES.items():
			assert frappe.db.has_index(f"tab{doctype}", name)
		assert indexes.apply_shop_indexes() == []

	def test_the_list_query_uses_the_index_for_its_order(self):
		indexes.apply_shop_indexes()

		plan = frappe.db.sql(
			"explain select name from `tabWebsite Item` where published = 1 order by ranking desc limit 6",
			as_dict=True,
		)

		assert plan[0]["key"] == "shop_list_index"

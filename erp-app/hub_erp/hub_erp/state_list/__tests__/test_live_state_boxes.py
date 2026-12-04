# License: MIT
"""Checks of the list of state boxes (`hub_erp_state_fields`) against a real site's meta: every state-like Data field of every
DocType, standard or custom, is on the list or on `scan.NOT_STATES`; every listed box is a Data field of its DocType with its
country field; and every listed DocType that is not a table runs the save check.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework mocked). On a
bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.state_list.__tests__.test_live_state_boxes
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

from hub_erp.state_list.fields import SITE_COUNTRY, state_fields
from hub_erp.state_list.scan import forgotten

CHECK = "hub_erp.state_list.validate.check_states"


class TestStateBoxesLive(IntegrationTestCase):
	def test_every_state_like_box_of_the_site_is_listed_or_named_as_not_a_state(self):
		data_fields = [
			(doctype, df.fieldname)
			for doctype in frappe.get_all("DocType", pluck="name")
			for df in frappe.get_meta(doctype).fields
			if df.fieldtype == "Data"
		]

		assert forgotten(data_fields, state_fields()) == []

	def test_every_listed_box_is_a_data_field_with_its_country_field_next_to_it(self):
		for doctype, rows in state_fields().items():
			meta = frappe.get_meta(doctype)
			for state_field, country_field in rows.items():
				assert meta.get_field(state_field).fieldtype == "Data", (doctype, state_field)
				if country_field != SITE_COUNTRY:
					assert meta.get_field(country_field), (doctype, country_field)

	def test_every_listed_doctype_that_is_not_a_table_runs_the_save_check(self):
		events = frappe.get_hooks("doc_events")
		for doctype in state_fields():
			if not frappe.get_meta(doctype).istable:
				assert CHECK in events.get(doctype, {}).get("validate", []), doctype

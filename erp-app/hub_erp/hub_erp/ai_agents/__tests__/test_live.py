# License: MIT
"""Checks of an AI agent's user on a real ERP site: the "AI agents" setup step makes the agent's user, role and
key, and the key reads a record its role may read and is refused one it may not.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.ai_agents.__tests__.test_live

The key's requests run on their own connection, so what the tests make is committed and deleted again.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests.test_api import FrappeAPITestCase

from hub_erp.access.rights import grant
from hub_erp.ai_agents.agent_users import ensure_agent_users

AGENT = "live-check"
USER = "hub-ai-live-check@erp.invalid"
ROLE = "Hub AI live-check"
CUSTOMER = "AIU Customer"
SUPPLIER = "AIU Supplier"


class TestAgentUserLive(FrappeAPITestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.pair = ensure_agent_users({AGENT: None})[AGENT]
		grant("Customer", ROLE, 0, ["read"])
		frappe.get_doc({"doctype": "Customer", "customer_name": CUSTOMER}).insert()
		frappe.get_doc(
			{"doctype": "Supplier", "supplier_name": SUPPLIER, "supplier_group": "All Supplier Groups"}
		).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		frappe.delete_doc_if_exists("Customer", CUSTOMER, force=True)
		frappe.delete_doc_if_exists("Supplier", SUPPLIER, force=True)
		frappe.delete_doc_if_exists("User", USER, force=True)
		frappe.db.delete("Custom DocPerm", {"role": ROLE})
		frappe.delete_doc_if_exists("Role", ROLE, force=True)
		frappe.db.commit()
		super().tearDownClass()

	def read_as_agent(self, doctype, name):
		auth = {"Authorization": f"token {self.pair.key}:{self.pair.secret}"}
		return self.get(self.resource(doctype, name), headers=auth)

	def test_the_setup_step_makes_the_agent_user_with_its_one_role_and_key(self):
		user = frappe.get_doc("User", USER)

		self.assertEqual([row.role for row in user.roles], [ROLE])
		self.assertEqual(user.api_key, self.pair.key)

	def test_the_agents_key_reads_a_record_its_role_may_read(self):
		response = self.read_as_agent("Customer", CUSTOMER)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.json["data"]["customer_name"], CUSTOMER)

	def test_the_agents_key_is_refused_a_record_its_role_may_not_read(self):
		response = self.read_as_agent("Supplier", SUPPLIER)

		self.assertEqual(response.status_code, 403)

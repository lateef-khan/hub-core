# License: MIT
"""Checks, on a real ERP site, that an AI agent's key may do only what the agent's own role allows: the framework's
automatic roles (`All`, `Desk User`) and shared records give it nothing, and a person keeps what those roles give.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.ai_agents.__tests__.test_live_own_rights

The keys' requests run on their own connection, so what the tests make is committed and deleted again.
"""

import json
import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.core.page.permission_manager.permission_manager import update as update_right
from frappe.tests.test_api import FrappeAPITestCase
from frappe.utils.password import check_password

from hub_erp.access.rights import grant
from hub_erp.ai_agents.agent_users import ensure_agent_users

AGENT = "own-rights"
USER = "hub-ai-own-rights@erp.invalid"
ROLE = "Hub AI own-rights"
PERSON = "aor-person@example.com"
PERSON_ROLE = "AOR Person"
CUSTOMER = "AOR Customer"
SUPPLIER = "AOR Supplier"
# Every record a test makes carries this, so tearDownClass finds and deletes it.
MARK = "aor-mark"
NEW_PASSWORD = "Aor-new-password-7319!"


def _made(doctype, field):
	return frappe.get_all(doctype, filters={field: ["like", f"%{MARK}%"]}, pluck="name")


class TestAgentOwnRightsLive(FrappeAPITestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.agent_auth = cls._auth(ensure_agent_users({AGENT: None})[AGENT])
		grant("Customer", ROLE, 0, ["read"])
		grant("Task", ROLE, 0, ["read", "write", "create"])
		if not frappe.db.exists("Role", PERSON_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": PERSON_ROLE, "desk_access": 1}).insert()
		person = frappe.get_doc(
			{
				"doctype": "User",
				"email": PERSON,
				"first_name": "AOR",
				"send_welcome_email": 0,
				"roles": [{"role": PERSON_ROLE}],
			}
		).insert()
		person.api_key = frappe.generate_hash(length=32)
		person.api_secret = frappe.generate_hash(length=32)
		person.save()
		cls.person_auth = {"Authorization": f"token {person.api_key}:{person.get_password('api_secret')}"}
		company = frappe.get_all("Company", pluck="name", limit=1)[0]
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": CUSTOMER,
				"credit_limits": [{"company": company, "credit_limit": 1000}],
			}
		).insert()
		frappe.get_doc(
			{"doctype": "Supplier", "supplier_name": SUPPLIER, "supplier_group": "All Supplier Groups"}
		).insert()
		frappe.share.add_docshare(
			"Supplier", SUPPLIER, USER, read=1, write=1, flags={"ignore_share_permission": True}
		)
		frappe.get_doc({"doctype": "Note", "title": f"{MARK} public", "public": 1}).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		for doctype, field in (
			("Contact", "first_name"),
			("ToDo", "description"),
			("Note", "title"),
			("Task", "subject"),
		):
			for name in _made(doctype, field):
				frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
		frappe.delete_doc_if_exists("Customer", CUSTOMER, force=True)
		frappe.delete_doc_if_exists("Supplier", SUPPLIER, force=True)
		for user, role in ((USER, ROLE), (PERSON, PERSON_ROLE)):
			frappe.delete_doc_if_exists("User", user, force=True)
			frappe.db.delete("Custom DocPerm", {"role": role})
			frappe.delete_doc_if_exists("Role", role, force=True)
		frappe.clear_cache()
		frappe.db.commit()
		super().tearDownClass()

	@staticmethod
	def _auth(pair):
		return {"Authorization": f"token {pair.key}:{pair.secret}"}

	def insert(self, doc, auth):
		return self.post(self.method("frappe.client.insert"), {"doc": doc}, headers=auth)

	def test_the_agent_cannot_make_a_record_its_own_role_may_not_make_and_nothing_is_saved(self):
		for doctype, field, doc in (
			(
				"Contact",
				"first_name",
				{"doctype": "Contact", "first_name": f"{MARK} forged", "email_ids": []},
			),
			("ToDo", "description", {"doctype": "ToDo", "description": f"{MARK} todo"}),
			("Note", "title", {"doctype": "Note", "title": f"{MARK} note", "public": 1}),
		):
			response = self.insert(doc, self.agent_auth)

			self.assertEqual(response.status_code, 403, doctype)
			self.assertFalse(frappe.db.exists(doctype, {field: doc[field]}), doctype)

	def test_the_agent_cannot_set_its_own_password(self):
		response = self.put(
			self.resource("User", USER), {"new_password": NEW_PASSWORD}, headers=self.agent_auth
		)

		self.assertEqual(response.status_code, 403)
		with self.assertRaises(frappe.AuthenticationError):
			check_password(USER, NEW_PASSWORD)

	def test_a_record_shared_with_the_agent_is_not_given_to_it(self):
		response = self.get(self.resource("Supplier", SUPPLIER), headers=self.agent_auth)

		self.assertEqual(response.status_code, 403)

	def test_a_list_of_a_doctype_its_own_role_may_not_read_is_empty(self):
		response = self.get(
			self.resource("Note"), {"filters": [["title", "like", f"%{MARK}%"]]}, headers=self.agent_auth
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.json["data"], [])

	def test_a_list_of_a_doctype_its_own_role_may_read_has_its_rows(self):
		response = self.get(
			self.resource("Customer"), {"filters": [["name", "=", CUSTOMER]]}, headers=self.agent_auth
		)

		self.assertEqual(response.json["data"], [{"name": CUSTOMER}])

	def test_a_child_table_list_has_the_rows_of_a_parent_its_own_role_may_read(self):
		response = self.get(
			self.method("frappe.client.get_list"),
			{
				"doctype": "Customer Credit Limit",
				"parent": "Customer",
				"filters": json.dumps({"parent": CUSTOMER}),
			},
			headers=self.agent_auth,
		)

		expected = frappe.get_all("Customer Credit Limit", filters={"parent": CUSTOMER}, pluck="name")
		self.assertEqual(len(expected), 1)
		self.assertEqual([row["name"] for row in response.json["message"]], expected)

	def test_a_person_with_the_same_automatic_roles_still_makes_a_contact(self):
		response = self.insert({"doctype": "Contact", "first_name": f"{MARK} person"}, self.person_auth)

		self.assertEqual(response.status_code, 200)

	def test_a_right_its_own_role_has_works_and_taken_away_in_role_permissions_manager_stops_the_next_call(
		self,
	):
		self.assertEqual(
			self.insert({"doctype": "Task", "subject": f"{MARK} before"}, self.agent_auth).status_code, 200
		)
		update_right("Task", ROLE, 0, "create", 0)
		frappe.db.commit()

		try:
			response = self.insert({"doctype": "Task", "subject": f"{MARK} after"}, self.agent_auth)
		finally:
			update_right("Task", ROLE, 0, "create", 1)
			frappe.db.commit()

		self.assertEqual(response.status_code, 403)

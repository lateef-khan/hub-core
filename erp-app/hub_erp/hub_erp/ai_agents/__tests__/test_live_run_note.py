"""Checks, on a real ERP site, that an AI agent's call with a run note (docs/erp-app/ai-agent-rights/run-note.md) reads and
lists only what both the agent and the note's person may read, and that a bad note is refused.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.ai_agents.__tests__.test_live_run_note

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

import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from frappe.tests.test_api import FrappeAPITestCase

from hub_erp.access.rights import grant
from hub_erp.ai_agents.agent_users import ensure_agent_users
from hub_erp.ai_agents.run_note import HEADER, make_note, make_person_note, site_key

AGENT = "run-note"
OTHER_AGENT = "run-note-other"
ROLE = "Hub AI run-note"
PERSON = "arn-person@example.com"
NO_CUSTOMERS = "arn-no-customers@example.com"
SHARED_ONLY = "arn-shared-only@example.com"
PERSON_ROLE = "ARN Person"
THEIRS = "ARN Customer Theirs"
NOT_THEIRS = "ARN Customer Not Theirs"


class TestRunNoteLive(FrappeAPITestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		pair = ensure_agent_users({AGENT: None})[AGENT]
		cls.key = f"token {pair.key}:{pair.secret}"
		grant("Customer", ROLE, 0, ["read"])
		if not frappe.db.exists("Role", PERSON_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": PERSON_ROLE, "desk_access": 1}).insert()
		grant("Customer", PERSON_ROLE, 0, ["read"])
		for email, roles in ((PERSON, [{"role": PERSON_ROLE}]), (NO_CUSTOMERS, []), (SHARED_ONLY, [])):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "ARN",
					"send_welcome_email": 0,
					"roles": roles,
				}
			).insert()
		for name in (THEIRS, NOT_THEIRS):
			frappe.get_doc({"doctype": "Customer", "customer_name": name}).insert()
		frappe.get_doc(
			{"doctype": "User Permission", "user": PERSON, "allow": "Customer", "for_value": THEIRS}
		).insert()
		frappe.share.add("Customer", THEIRS, SHARED_ONLY, read=1)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		frappe.db.delete("User Permission", {"user": PERSON})
		frappe.db.delete("DocShare", {"user": SHARED_ONLY})
		for name in (THEIRS, NOT_THEIRS):
			frappe.delete_doc_if_exists("Customer", name, force=True)
		for user in (f"hub-ai-{AGENT}@erp.invalid", PERSON, NO_CUSTOMERS, SHARED_ONLY):
			frappe.delete_doc_if_exists("User", user, force=True)
		for role in (ROLE, PERSON_ROLE):
			frappe.db.delete("Custom DocPerm", {"role": role})
			frappe.delete_doc_if_exists("Role", role, force=True)
		frappe.clear_cache()
		frappe.db.commit()
		super().tearDownClass()

	def headers(self, note=None):
		return {"Authorization": self.key, **({HEADER: note} if note else {})}

	def customers(self, note=None):
		response = self.get(
			self.resource("Customer"),
			{"filters": [["name", "like", "ARN Customer%"]]},
			headers=self.headers(note),
		)
		self.assertEqual(response.status_code, 200, response.text)

		return sorted(row["name"] for row in response.json["data"])

	def test_with_no_note_the_agent_lists_what_its_own_role_may_read(self):
		self.assertEqual(self.customers(), [NOT_THEIRS, THEIRS])

	def test_with_a_persons_note_the_list_holds_only_what_both_may_read(self):
		self.assertEqual(self.customers(make_person_note(PERSON, AGENT, "thread-1")), [THEIRS])

	def test_a_person_who_may_read_no_customer_gets_an_empty_list(self):
		self.assertEqual(self.customers(make_person_note(NO_CUSTOMERS, AGENT, "thread-1")), [])

	def test_a_person_with_no_customer_role_lists_only_the_customer_shared_with_them(self):
		self.assertEqual(self.customers(make_person_note(SHARED_ONLY, AGENT, "thread-1")), [THEIRS])

	def test_with_a_persons_note_a_record_the_person_may_not_read_is_refused(self):
		note = make_person_note(PERSON, AGENT, "thread-1")

		theirs = self.get(self.resource("Customer", THEIRS), headers=self.headers(note))
		not_theirs = self.get(self.resource("Customer", NOT_THEIRS), headers=self.headers(note))

		self.assertEqual((theirs.status_code, not_theirs.status_code), (200, 403))

	def test_a_note_for_another_agent_signed_by_another_key_or_ran_out_is_refused(self):
		now = time.time()
		other_key = Ed25519PrivateKey.from_private_bytes(b"a" * 32)

		for note in (
			make_person_note(PERSON, OTHER_AGENT, "thread-1"),
			make_note(other_key, person=PERSON, agent=AGENT, thread="thread-1", now=now),
			make_note(site_key(), person=PERSON, agent=AGENT, thread="thread-1", now=now - 3600),
		):
			response = self.get(self.resource("Customer"), headers=self.headers(note))

			self.assertEqual(response.status_code, 401, response.text)

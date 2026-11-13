# License: MIT
"""Checks of the AI agent's access on a real ERPNext site: the agent drafts, cannot submit, cannot move a
record out of a person's first state, and cannot edit a record a person has taken over.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with
Frappe mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.access.agent.__tests__.test_live

Everything the tests make is rolled back at the end.
"""

import unittest
from contextlib import contextmanager
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.desk.form import assign_to
from frappe.model.workflow import WorkflowTransitionError, apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from hub_erp.access.agent import workflows
from hub_erp.access.agent.apply import apply_agent_access
from hub_erp.access.hub_roles import AGENT_ROLE as ROLE
from hub_erp.access.hub_roles import AGENT_USER as USER
from hub_erp.service.patches import let_people_accept_their_own_review as patch

COMPANY = "Test Company"
PERSON = "ag-person@example.com"
OTHER_PERSON = "ag-other@example.com"


@contextmanager
def as_user(email):
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user("Administrator")


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert()


def make_masters():
	frappe.set_user("Administrator")
	if not frappe.db.exists("Customer", "AG Customer"):
		frappe.get_doc({"doctype": "Customer", "customer_name": "AG Customer"}).insert()
	if not frappe.db.exists("Item", "AG-PART"):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": "AG-PART",
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert()
	for email in (PERSON, OTHER_PERSON):
		make_user(email, ["Maintenance User", "Projects User", "Sales User"])


def quotation():
	return frappe.get_doc(
		{
			"doctype": "Quotation",
			"quotation_to": "Customer",
			"party_name": "AG Customer",
			"company": COMPANY,
			"transaction_date": nowdate(),
			"valid_till": add_days(nowdate(), 30),
			"items": [{"item_code": "AG-PART", "qty": 1, "rate": 10}],
		}
	)


def claim():
	return frappe.get_doc(
		{
			"doctype": "Warranty Claim",
			"customer": "AG Customer",
			"complaint": "Belt slips. Agent draft from a chat.",
			"item_code": "AG-PART",
		}
	)


def state_of(doc):
	return frappe.db.get_value(doc.doctype, doc.name, "workflow_state")


class TestAgentAccessLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()

	def test_the_role_may_read_create_and_write_drafts_and_never_submit_cancel_amend_or_delete(self):
		rows = frappe.get_all("Custom DocPerm", filters={"role": ROLE}, fields=["*"])
		by_doctype = {row.parent: row for row in rows}
		for doctype in ("Quotation", "Sales Order", "Task", "Issue", "Stock Entry"):
			row = by_doctype[doctype]
			assert (row.read, row.write, row.create) == (1, 1, 1), doctype
		for doctype in ("Item", "Customer", "Serial No"):
			row = by_doctype[doctype]
			assert (row.read, row.write, row.create) == (1, 0, 0), doctype
		assert "Timesheet" not in by_doctype
		for row in rows:
			assert (row.submit, row.cancel, row.amend, row.delete) == (0, 0, 0, 0), row.parent

	def test_the_agent_makes_drafts_a_person_submits(self):
		with as_user(USER):
			draft = quotation().insert()
			assert (draft.docstatus, draft.owner) == (0, USER)
			draft.items[0].rate = 45
			draft.save()
		with as_user(PERSON):
			draft.reload().submit()
		assert frappe.db.get_value("Quotation", draft.name, ["docstatus", "owner"]) == (1, USER)

	def test_the_agent_cannot_submit_cancel_or_delete(self):
		with as_user(USER):
			draft = quotation().insert()
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc("Quotation", draft.name).submit()
			with self.assertRaises(frappe.PermissionError):
				frappe.client.submit(frappe.get_doc("Quotation", draft.name).as_dict())
			with self.assertRaises(frappe.PermissionError):
				frappe.delete_doc("Quotation", draft.name)
		assert frappe.db.get_value("Quotation", draft.name, "docstatus") == 0
		with as_user(PERSON):
			draft.reload().submit()
		with as_user(USER), self.assertRaises(frappe.PermissionError):
			draft.reload().cancel()
		assert frappe.db.get_value("Quotation", draft.name, "docstatus") == 1

	def test_the_agent_cannot_change_a_submitted_record_a_person_can(self):
		if not frappe.db.exists("Letter Head", "AG Letter"):
			frappe.get_doc({"doctype": "Letter Head", "letter_head_name": "AG Letter"}).insert()
		with as_user(USER):
			order = frappe.get_doc(
				{
					"doctype": "Sales Order",
					"customer": "AG Customer",
					"company": COMPANY,
					"delivery_date": add_days(nowdate(), 7),
					"items": [{"item_code": "AG-PART", "qty": 1, "rate": 10}],
				}
			).insert()
		with as_user(PERSON):
			order.reload().submit()
		# Letter Head is one of the few fields Frappe lets anyone with Write change after Submit.
		with as_user(USER):
			late = frappe.get_doc("Sales Order", order.name)
			late.letter_head = "AG Letter"
			with self.assertRaises(frappe.PermissionError):
				late.save()
		assert frappe.db.get_value("Sales Order", order.name, "letter_head") != "AG Letter"
		with as_user(PERSON):
			edited = frappe.get_doc("Sales Order", order.name)
			edited.letter_head = "AG Letter"
			edited.save()
		assert frappe.db.get_value("Sales Order", order.name, "letter_head") == "AG Letter"

	def test_a_claim_and_a_task_the_agent_makes_wait_in_proposed(self):
		with as_user(USER):
			new_claim = claim().insert()
			new_task = frappe.get_doc({"doctype": "Task", "subject": "Look at the belt"}).insert()
		assert state_of(new_claim) == "Proposed" and state_of(new_task) == "Proposed"
		assert (new_claim.status, new_task.status) == ("Open", "Open")  # ERPNext's own status is untouched

	def test_the_agent_cannot_move_a_claim_or_a_task_out_of_proposed(self):
		for doc, accepted in (
			(claim(), "Open"),
			(frappe.get_doc({"doctype": "Task", "subject": "Look at the belt"}), "Scheduled"),
		):
			with as_user(USER):
				doc.insert()
				with self.assertRaises(WorkflowTransitionError):
					apply_workflow(doc, "Approve")
				doc.workflow_state = accepted
				with self.assertRaises(frappe.PermissionError):
					doc.save()
			assert state_of(doc) == "Proposed", doc.doctype

	def test_a_claim_and_a_task_a_person_makes_start_accepted(self):
		with as_user(PERSON):
			own_claim = claim().insert()
			own_task = frappe.get_doc({"doctype": "Task", "subject": "Look at the belt"}).insert()
		assert (own_claim.workflow_state, own_task.workflow_state) == ("Open", "Scheduled")
		assert state_of(own_claim) == "Open" and state_of(own_task) == "Scheduled"

	def test_a_person_accepts_the_agents_draft(self):
		with as_user(USER):
			drafted = claim().insert()
		with as_user(PERSON):
			assert apply_workflow(drafted, "Approve").workflow_state == "Open"
		assert state_of(drafted) == "Open"

	def test_a_person_accepts_a_draft_they_made_themselves(self):
		# A person's own record waits only when it was made before its Workflow's hook, or put back in Proposed.
		with as_user(PERSON):
			own = frappe.get_doc({"doctype": "Task", "subject": "Look at the belt"}).insert()
		frappe.db.set_value("Task", own.name, "workflow_state", "Proposed")
		with as_user(PERSON):
			assert apply_workflow(frappe.get_doc("Task", own.name), "Approve").workflow_state == "Scheduled"

	def test_the_workflows_let_people_accept_their_own_and_leave_the_status_to_the_title(self):
		for document_type in ("Warranty Claim", "Task"):
			workflow = frappe.get_doc("Workflow", f"{document_type} Review")
			assert workflow.override_status == 1
			assert {row.allow_self_approval for row in workflow.transitions} == {1}

	def test_the_patch_brings_an_older_workflow_to_the_same_and_leaves_other_workflows_alone(self):
		for document_type in ("Warranty Claim", "Task"):
			name = f"{document_type} Review"
			frappe.db.set_value("Workflow", name, "override_status", 0)
			frappe.db.set_value("Workflow Transition", {"parent": name}, "allow_self_approval", 0)
		frappe.clear_cache()
		with as_user(PERSON):
			own = claim().insert()
		frappe.db.set_value("Warranty Claim", own.name, "workflow_state", "Proposed")
		with as_user(PERSON):
			own = frappe.get_doc("Warranty Claim", own.name)
			with self.assertRaises(frappe.ValidationError):
				apply_workflow(own, "Approve")  # the old behaviour: the maker is refused
		patch.execute()
		frappe.clear_cache()
		for document_type in ("Warranty Claim", "Task"):
			workflow = frappe.get_doc("Workflow", f"{document_type} Review")
			assert workflow.override_status == 1
			assert {row.allow_self_approval for row in workflow.transitions} == {1}
		with as_user(PERSON):
			assert (
				apply_workflow(frappe.get_doc("Warranty Claim", own.name), "Approve").workflow_state == "Open"
			)
		with as_user(USER):
			agent_draft = claim().insert()
			with self.assertRaises(WorkflowTransitionError):
				apply_workflow(agent_draft, "Approve")

	def test_the_agent_cannot_edit_an_accepted_claim_but_a_person_can(self):
		with as_user(USER):
			drafted = claim().insert()
		with as_user(PERSON):
			apply_workflow(drafted, "Approve")
		with as_user(USER):
			late = frappe.get_doc("Warranty Claim", drafted.name)
			late.resolution_details = "Changed by the agent after approval"
			with self.assertRaises(frappe.PermissionError):
				late.save()
		assert not frappe.db.get_value("Warranty Claim", drafted.name, "resolution_details")
		with as_user(PERSON):
			edited = frappe.get_doc("Warranty Claim", drafted.name)
			edited.resolution_details = "Belt replaced"
			edited.save()
		assert frappe.db.get_value("Warranty Claim", drafted.name, "resolution_details") == "Belt replaced"

	def test_the_agent_cannot_edit_a_claim_while_it_waits_for_a_person(self):
		with as_user(USER):
			drafted = claim().insert()
			drafted.complaint = "Rewritten by the agent"
			with self.assertRaises(frappe.PermissionError):
				drafted.save()

	def test_the_agent_can_comment_and_assign_the_draft_to_a_person(self):
		with as_user(USER):
			drafted = claim().insert()
			frappe.get_doc(
				{
					"doctype": "Comment",
					"comment_type": "Comment",
					"reference_doctype": "Warranty Claim",
					"reference_name": drafted.name,
					"content": "Agent draft: customer says belt slips; source chat #123",
				}
			).insert()
			assign_to.add(
				{
					"doctype": "Warranty Claim",
					"name": drafted.name,
					"assign_to": [PERSON],
					"description": "Review agent draft",
				}
			)
		assert frappe.db.exists("ToDo", {"reference_name": drafted.name, "allocated_to": PERSON})
		assert frappe.db.exists("Comment", {"reference_name": drafted.name, "owner": USER})

	def test_an_edit_by_the_agent_leaves_a_version_row_where_erpnext_tracked_nothing(self):
		with as_user(USER):
			draft = quotation().insert()
			draft.items[0].rate = 99
			draft.save(ignore_version=False)  # Frappe skips versions while it runs tests
		versions = frappe.get_all(
			"Version", filters={"ref_doctype": "Quotation", "docname": draft.name}, fields=["owner"]
		)
		assert [row.owner for row in versions] == [USER]

	def test_a_second_run_changes_nothing(self):
		assert apply_agent_access() == []

	def test_the_user_has_the_one_role_and_no_desk_access(self):
		roles = frappe.get_all("Has Role", filters={"parent": USER, "parenttype": "User"}, pluck="role")
		assert roles == [ROLE]
		assert not frappe.db.get_value("Role", ROLE, "desk_access")


class TestExistingRecordsLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()

	def tearDown(self):
		frappe.clear_cache()

	def test_records_made_before_the_workflow_are_in_the_accepted_state_not_proposed(self):
		frappe.delete_doc("Workflow", "Warranty Claim Review")
		frappe.clear_cache()
		old = claim().insert()
		assert not frappe.db.get_value("Warranty Claim", old.name, "workflow_state")
		assert workflows.apply_workflows() == ["Warranty Claim"]
		assert state_of(old) == "Open"
		with as_user(USER):
			new = claim().insert()
		assert state_of(new) == "Proposed"

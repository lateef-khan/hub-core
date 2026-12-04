# License: MIT
"""Checks of the review of an AI agent's drafts on a real ERP site: a claim or a Task an agent's own user makes
waits in "Proposed", only a person's role moves it on, and a record a person makes starts accepted.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.review.__tests__.test_live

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
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.desk.form import assign_to
from frappe.model.workflow import WorkflowPermissionError, WorkflowTransitionError, apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from hub_erp.ai_agents.__tests__.live_agent import DRAFT, READ, make_agent
from hub_erp.service.patches import let_people_accept_their_own_review as patch
from hub_erp.service.review import workflows
from hub_erp.service.review.apply import apply_review

COMPANY = "Test Company"
PERSON = "ag-person@example.com"
OTHER_PERSON = "ag-other@example.com"
USER = "hub-ai-review-test@erp.invalid"
AGENT_RIGHTS = {
	"Warranty Claim": DRAFT,
	"Task": DRAFT,
	"Quotation": DRAFT,
	"Comment": ("read", "create"),
	# What a Quotation draft links to.
	**dict.fromkeys(
		(
			"Customer",
			"Customer Group",
			"Item",
			"Item Group",
			"Item Price",
			"Price List",
			"Company",
			"Account",
			"Cost Center",
			"Warehouse",
			"UOM",
			"Currency",
			"Territory",
			"Address",
			"Contact",
			"Selling Settings",
			"Sales Taxes and Charges Template",
			"Payment Terms Template",
			"Terms and Conditions",
		),
		READ,
	),
}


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
	make_agent("review-test", AGENT_RIGHTS)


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


class TestReviewLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()

	def test_a_claim_and_a_task_the_agent_makes_wait_in_proposed(self):
		with as_user(USER):
			new_claim = claim().insert()
			new_task = frappe.get_doc({"doctype": "Task", "subject": "Look at the belt"}).insert()
		assert state_of(new_claim) == "Proposed" and state_of(new_task) == "Proposed"
		assert (new_claim.status, new_task.status) == ("Open", "Open")  # The ERP's own status is untouched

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
				with self.assertRaises(WorkflowPermissionError):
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
			draft.save(ignore_version=False)  # The framework skips versions while it runs tests
		versions = frappe.get_all(
			"Version", filters={"ref_doctype": "Quotation", "docname": draft.name}, fields=["owner"]
		)
		assert [row.owner for row in versions] == [USER]

	def test_a_second_run_changes_nothing(self):
		assert apply_review() == []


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

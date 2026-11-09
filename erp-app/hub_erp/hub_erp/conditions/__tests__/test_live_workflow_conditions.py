# License: MIT
"""Checks of the condition helpers in a Workflow on a real ERPNext site, with Frappe's own Workflow code.

The guard for a Frappe update: Hub Core gives Workflow conditions its helpers by wrapping Frappe's
`get_workflow_safe_globals` (`conditions/workflow.py`). These tests ask Frappe's real `get_transitions` which actions
an order has, so a Frappe update that renames or stops calling that function fails here instead of turning every
condition that uses a helper into an error.

The rule is the repeat-unit example of `docs/workflow-guards.md`: an order from a Warranty Claim needs approval when
the same unit had another claim in the last 90 days.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with Frappe mocked).
On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.conditions.__tests__.test_live_workflow_conditions

Everything a test makes is rolled back at its end. The Workflow is deleted when the class ends.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.model.workflow import get_transitions
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from hub_erp.conditions import workflow as workflow_conditions
from hub_erp.service import billing
from hub_erp.service.__tests__.test_live_billing import new_claim, part, price
from hub_erp.service.__tests__.test_live_claims import OTHER_UNIT, PART, UNIT, cover, make_masters

WORKFLOW = "WC Sales Order Approval"
REPEAT_UNIT = (
	'count("Warranty Claim", {"serial_no": value("Warranty Claim", doc.warranty_claim, "serial_no"), '
	'"name": ["!=", doc.warranty_claim], "creation": [">=", days_ago(90)]}) > 0'
)


def make_workflow():
	for state in ("Draft", "Pending Approval", "Submitted"):
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state}).insert()
	for action in ("Submit", "Ask approval"):
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert()

	if frappe.db.exists("Workflow", WORKFLOW):
		frappe.delete_doc("Workflow", WORKFLOW)

	frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": WORKFLOW,
			"document_type": "Sales Order",
			"is_active": 1,
			"override_status": 1,
			"send_email_alert": 0,
			"workflow_state_field": "workflow_state",
			"states": [
				{"state": "Draft", "doc_status": "0", "allow_edit": "Sales User"},
				{"state": "Pending Approval", "doc_status": "0", "allow_edit": "Sales Manager"},
				{"state": "Submitted", "doc_status": "1", "allow_edit": "Sales User"},
			],
			"transitions": [
				{
					"state": "Draft",
					"action": "Submit",
					"next_state": "Submitted",
					"allowed": "Sales User",
					"condition": f"not ({REPEAT_UNIT})",
				},
				{
					"state": "Draft",
					"action": "Ask approval",
					"next_state": "Pending Approval",
					"allowed": "Sales User",
					"condition": REPEAT_UNIT,
				},
			],
		}
	).insert()


def order_for(serial_no):
	claim = new_claim([part(covered=1)], serial_no=serial_no)
	return billing.make_sales_order(claim.name).insert()


def actions(order):
	return [row.action for row in get_transitions(frappe.get_doc("Sales Order", order.name))]


class TestWorkflowConditionsLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		make_masters()
		cover(UNIT, parts_days=365, labor_days=-1)
		cover(OTHER_UNIT, parts_days=365, labor_days=-1)
		price(PART, 60)
		make_workflow()

		# What the `before_request` and `before_job` hooks do in a web request or a job; a test run has neither.
		workflow_conditions.install()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()

		# Saving a Workflow adds its state field to the DocType, a schema change that commits; so the Workflow is
		# deleted and committed here, or the site's other tests would find Sales Order under it.
		if frappe.db.exists("Workflow", WORKFLOW):
			frappe.delete_doc("Workflow", WORKFLOW)
			frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("workflow_conditions")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="workflow_conditions")

	def test_the_first_claim_on_a_unit_submits_and_a_second_within_90_days_asks_for_approval(self):
		first = order_for(OTHER_UNIT)
		self.assertEqual(actions(first), ["Submit"])

		second = order_for(OTHER_UNIT)
		self.assertEqual(actions(second), ["Ask approval"])

	def test_a_claim_on_the_unit_older_than_90_days_does_not_count(self):
		old = order_for(UNIT)
		frappe.db.set_value("Warranty Claim", old.warranty_claim, "creation", add_days(now_datetime(), -120))

		self.assertEqual(actions(order_for(UNIT)), ["Submit"])

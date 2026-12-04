# License: MIT
"""Checks of the Workflow guards on a real ERP site, with the example setup of `docs/erp-app/workflow-guards.md`: a Workflow on
Sales Order that sends an order with a line Given Under Warranty to the Warranty Approver Role before it may be
submitted. The condition reads the order's own lines; no field is added to Sales Order.

The ways in are the framework's own: `Document.submit()` (what the form's Submit and the REST API's submit call),
`Document.save()`, `apply_workflow` (the Workflow's action buttons) and the ERP's Update Items (`update_child_qty_rate`).
The free lines come from a covered Warranty Claim, as in `service/__tests__/test_live_billing.py`.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework mocked).
On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.workflow_guards.__tests__.test_live_workflow_guards

Everything a test makes is rolled back at its end. The Workflow is deleted when the class ends, so the site's other
tests see Sales Order without it.
"""

import json
import unittest
from contextlib import contextmanager
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from erpnext.controllers.accounts_controller import update_child_qty_rate
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase

from hub_erp.service import billing
from hub_erp.service.__tests__.test_live_billing import new_claim, part, price
from hub_erp.service.__tests__.test_live_claims import (
	COMPANY,
	CUSTOMER,
	PART,
	UNIT,
	cover,
	make_masters,
)
from hub_erp.workflow_guards.apply import apply_workflow_guards

WORKFLOW = "WG Sales Order Approval"
APPROVER_ROLE = "Maintenance Manager"  # Support Settings' Warranty Approver Role when it is blank
REP = "wg-rep@example.com"
APPROVER = "wg-approver@example.com"
CLERK = "wg-clerk@example.com"  # may take Draft's Ask approval, but is not a Draft editor
CLERK_ROLE = "Sales Manager"
FREE_LINE_FIELDS = (
	"item_code",
	"qty",
	"rate",
	"uom",
	"conversion_factor",
	"given_under_warranty",
	"warranty_claim_part",
)
HAS_FREE_LINE = '[row for row in doc.get("items") if row.given_under_warranty]'


@contextmanager
def as_user(email):
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user("Administrator")


def make_user(email, *roles):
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


def make_workflow():
	for state in ("Draft", "Pending Approval", "Approved", "Submitted", "Cancelled"):
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state}).insert()
	for action in ("Submit", "Ask approval", "Approve", "Refuse", "Cancel"):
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
			"submit_only_through_workflow": 1,
			"enforce_allow_edit": 1,
			"states": [
				{"state": "Draft", "doc_status": "0", "allow_edit": "Sales User"},
				{"state": "Pending Approval", "doc_status": "0", "allow_edit": APPROVER_ROLE},
				{"state": "Approved", "doc_status": "0", "allow_edit": APPROVER_ROLE},
				{"state": "Submitted", "doc_status": "1", "allow_edit": "Sales User"},
				{"state": "Cancelled", "doc_status": "2", "allow_edit": "Sales User"},
			],
			"transitions": [
				transition("Draft", "Submit", "Submitted", "Sales User", f"not {HAS_FREE_LINE}"),
				transition("Draft", "Ask approval", "Pending Approval", "Sales User", HAS_FREE_LINE),
				transition("Draft", "Ask approval", "Pending Approval", CLERK_ROLE, HAS_FREE_LINE),
				transition("Pending Approval", "Approve", "Approved", APPROVER_ROLE, allow_self_approval=0),
				transition("Pending Approval", "Refuse", "Draft", APPROVER_ROLE, allow_self_approval=0),
				transition("Approved", "Submit", "Submitted", "Sales User"),
				transition("Submitted", "Cancel", "Cancelled", "Sales User"),
			],
		}
	).insert()


def transition(state, action, next_state, allowed, condition=None, allow_self_approval=1):
	return {
		"state": state,
		"action": action,
		"next_state": next_state,
		"allowed": allowed,
		"condition": condition,
		"allow_self_approval": allow_self_approval,
	}


def set_box(fieldname, value):
	frappe.db.set_value("Workflow", WORKFLOW, fieldname, value)
	frappe.clear_document_cache("Workflow", WORKFLOW)


def warranty_order(paid_line=False):
	"""The rep's draft order of a part the unit's coverage makes free, and with `paid_line` one more at its price."""
	claim = new_claim([part(covered=1), *([part()] if paid_line else [])])
	order = billing.make_sales_order(claim.name).insert()
	frappe.db.set_value("Sales Order", order.name, "owner", REP)
	assert [line.given_under_warranty for line in order.items] == [1, 0][: len(order.items)]
	return order.name


def approved_and_submitted(name):
	with as_user(REP):
		act(name, "Ask approval")
	with as_user(APPROVER):
		act(name, "Approve")
	with as_user(REP):
		act(name, "Submit")


def update_items(name, quantities):
	"""The ERP's Update Items on a submitted order: each line's new quantity, at its own rate."""
	doc = frappe.get_doc("Sales Order", name)
	rows = [
		{"docname": row.name, "item_code": row.item_code, "qty": qty, "rate": row.rate}
		for row, qty in zip(doc.items, quantities, strict=True)
	]
	update_child_qty_rate("Sales Order", json.dumps(rows), name)
	return [row.qty for row in frappe.get_doc("Sales Order", name).items]


def change_unit(name, uom, conversion_factor):
	"""The ERP's Update Items on a submitted order: the first line's unit changed, its Qty kept."""
	doc = frappe.get_doc("Sales Order", name)
	row = doc.items[0]
	rows = [
		{
			"docname": row.name,
			"item_code": row.item_code,
			"qty": row.qty,
			"rate": row.rate,
			"uom": uom,
			"conversion_factor": conversion_factor,
		}
	]
	update_child_qty_rate("Sales Order", json.dumps(rows), name)


def add_unit(item_code, uom, conversion_factor):
	item = frappe.get_doc("Item", item_code)
	if not [row for row in item.uoms if row.uom == uom]:
		item.append("uoms", {"uom": uom, "conversion_factor": conversion_factor})
		item.save()


def order_values():
	return {
		"doctype": "Sales Order",
		"customer": CUSTOMER,
		"company": COMPANY,
		"delivery_date": frappe.utils.add_days(frappe.utils.nowdate(), 7),
		"items": [{"item_code": PART, "qty": 1, "rate": 60}],
	}


def ordinary_order():
	"""The rep's draft order of a part at its price."""
	with as_user(REP):
		order = frappe.get_doc(order_values()).insert()
	return order.name


def submit(name):
	"""A plain Submit, as the form's Submit button and the REST API's submit do it."""
	doc = frappe.get_doc("Sales Order", name)
	doc.submit()
	return state(name)


def act(name, action):
	apply_workflow(frappe.get_doc("Sales Order", name), action)
	return state(name)


def state(name):
	return tuple(frappe.db.get_value("Sales Order", name, ["workflow_state", "docstatus"]))


class TestWorkflowGuardsLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		apply_workflow_guards()
		make_masters()
		cover(UNIT, parts_days=365, labor_days=-1)
		price(PART, 60)
		make_user(REP, "Sales User")
		make_user(APPROVER, "Sales User", APPROVER_ROLE)
		make_user(
			CLERK, CLERK_ROLE, "Stock User", "Accounts User"
		)  # these read the Items and Accounts a save looks up
		make_workflow()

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
		frappe.db.savepoint("workflow_guards")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="workflow_guards")
		frappe.clear_document_cache("Workflow", WORKFLOW)

	def test_a_plain_submit_of_an_order_with_a_free_line_is_refused_until_the_approver_approves(self):
		name = warranty_order()

		with as_user(REP), self.assertRaisesRegex(frappe.ValidationError, "use the Workflow's actions"):
			submit(name)
		with as_user(REP):
			self.assertEqual(act(name, "Ask approval"), ("Pending Approval", 0))
		with as_user(REP), self.assertRaisesRegex(frappe.ValidationError, "use the Workflow's actions"):
			submit(name)
		with as_user(APPROVER):
			self.assertEqual(act(name, "Approve"), ("Approved", 0))
		with as_user(REP):
			self.assertEqual(submit(name), ("Submitted", 1))

	def test_a_plain_submit_of_an_order_with_no_free_line_goes_through_as_the_workflows_submit(self):
		name = ordinary_order()

		with as_user(REP):
			self.assertEqual(submit(name), ("Submitted", 1))

	def test_an_order_with_no_free_line_inserted_already_submitted_goes_through_as_the_workflows_submit(self):
		with as_user(REP):
			order = frappe.get_doc({**order_values(), "docstatus": 1}).insert()

		self.assertEqual(state(order.name), ("Submitted", 1))

	def test_code_that_submits_with_ignore_permissions_is_held_to_the_condition_only(self):
		ordinary, free = ordinary_order(), warranty_order()

		def system_submit(name):
			doc = frappe.get_doc("Sales Order", name)
			doc.flags.ignore_permissions = True
			doc.submit()
			return state(name)

		self.assertEqual(system_submit(ordinary), ("Submitted", 1))
		with self.assertRaisesRegex(frappe.ValidationError, "use the Workflow's actions"):
			system_submit(free)

	def test_a_submit_that_also_names_another_draft_state_is_refused(self):
		name = warranty_order()

		with as_user(REP), self.assertRaisesRegex(frappe.ValidationError, "use the Workflow's actions"):
			doc = frappe.get_doc("Sales Order", name)
			doc.workflow_state = "Pending Approval"
			doc.submit()

	def test_a_submit_that_names_the_submitted_state_and_adds_a_free_line_in_the_same_call_is_refused(self):
		name = ordinary_order()
		claim = new_claim([part(covered=1)])
		free_line = billing.make_sales_order(claim.name).items[0].as_dict()

		with as_user(REP), self.assertRaisesRegex(frappe.ValidationError, "use the Workflow's actions"):
			doc = frappe.get_doc("Sales Order", name)
			doc.append("items", {key: free_line[key] for key in FREE_LINE_FIELDS})
			doc.workflow_state = "Submitted"
			doc.submit()

	def test_with_the_box_unticked_a_plain_submit_skips_the_workflow_as_frappe_does(self):
		set_box("submit_only_through_workflow", 0)
		set_box("enforce_allow_edit", 0)
		name = warranty_order()

		with as_user(REP):
			self.assertEqual(submit(name), ("Submitted", 1))

	def test_while_the_order_waits_for_approval_the_rep_cannot_change_its_lines_or_its_header(self):
		name = warranty_order()
		with as_user(REP):
			act(name, "Ask approval")

		with as_user(REP), self.assertRaisesRegex(frappe.PermissionError, "you may not change it now"):
			doc = frappe.get_doc("Sales Order", name)
			doc.items[0].qty = 5
			doc.save()
		with as_user(REP), self.assertRaisesRegex(frappe.PermissionError, "you may not change it now"):
			doc = frappe.get_doc("Sales Order", name)
			doc.append("items", {"item_code": PART, "qty": 1, "rate": 60})
			doc.save()
		with as_user(REP), self.assertRaisesRegex(frappe.PermissionError, "you may not change it now"):
			doc = frappe.get_doc("Sales Order", name)
			doc.po_no = "PO-1"
			doc.save()

	def test_a_user_who_only_takes_the_transition_may_ask_approval_when_a_line_image_goes_from_empty_to_none(
		self,
	):
		name = warranty_order()
		line = frappe.get_doc("Sales Order", name).items[0]
		self.assertFalse(frappe.db.get_value("Item", line.item_code, "image"))  # fetch_from will give None
		frappe.db.set_value("Sales Order Item", line.name, "image", "")

		with as_user(CLERK):
			self.assertEqual(act(name, "Ask approval"), ("Pending Approval", 0))

	def test_a_user_who_only_takes_the_transition_may_not_change_a_line_or_a_header_field_in_the_same_save(
		self,
	):
		name = warranty_order()

		with as_user(CLERK), self.assertRaisesRegex(frappe.PermissionError, "you may not change it now"):
			doc = frappe.get_doc("Sales Order", name)
			doc.items[0].qty = 5
			doc.workflow_state = "Pending Approval"
			doc.save()
		with as_user(CLERK), self.assertRaisesRegex(frappe.PermissionError, "you may not change it now"):
			doc = frappe.get_doc("Sales Order", name)
			doc.po_no = "PO-3"
			doc.workflow_state = "Pending Approval"
			doc.save()

	def test_the_approver_may_change_the_order_while_it_waits_and_the_rep_may_take_the_submit_after(self):
		name = warranty_order()
		with as_user(REP):
			act(name, "Ask approval")

		with as_user(APPROVER):
			doc = frappe.get_doc("Sales Order", name)
			doc.po_no = "PO-1"
			doc.save()
			act(name, "Approve")
		with as_user(REP):
			self.assertEqual(act(name, "Submit"), ("Submitted", 1))
		self.assertEqual(frappe.db.get_value("Sales Order", name, "po_no"), "PO-1")

	def test_code_that_saves_with_ignore_permissions_may_change_the_order_in_any_state(self):
		name = warranty_order()
		with as_user(REP):
			act(name, "Ask approval")

		with as_user(REP):
			doc = frappe.get_doc("Sales Order", name)
			doc.po_no = "PO-2"
			doc.flags.ignore_permissions = True
			doc.save()
		self.assertEqual(frappe.db.get_value("Sales Order", name, "po_no"), "PO-2")

	def test_after_submit_only_the_approver_may_raise_the_qty_of_a_free_line(self):
		name = warranty_order(paid_line=True)
		approved_and_submitted(name)

		with as_user(REP), self.assertRaisesRegex(frappe.ValidationError, "Row 1"):
			update_items(name, [2, 1])
		with as_user(REP):
			self.assertEqual(update_items(name, [1, 3]), [1, 3])
		with as_user(APPROVER):
			self.assertEqual(update_items(name, [2, 3]), [2, 3])

	def test_after_submit_the_rep_may_not_move_a_free_line_to_a_bigger_unit(self):
		add_unit(PART, "Box", 10)
		name = warranty_order()
		approved_and_submitted(name)

		with as_user(REP), self.assertRaisesRegex(frappe.ValidationError, "Row 1"):
			change_unit(name, "Box", 10)

	def test_the_submit_box_is_refused_while_a_role_that_may_take_a_submit_transition_has_no_submit_right(
		self,
	):
		def with_guest_submit(box):
			workflow = frappe.get_doc("Workflow", WORKFLOW)
			workflow.append("transitions", transition("Approved", "Submit", "Submitted", "Guest"))
			workflow.submit_only_through_workflow = box
			return workflow

		with self.assertRaisesRegex(frappe.ValidationError, "Guest"):
			with_guest_submit(1).save()

		with_guest_submit(0).save()

# License: MIT
"""Checks of the Issue Type tree on a real ERP site: the root group, a child under a group, the Tree view's rows, the
refusals a nested set makes, and an Issue that still names its type.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_issue_type_tree

Everything the tests make is rolled back at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.desk.treeview import get_children
from frappe.tests import IntegrationTestCase
from frappe.utils.nestedset import NestedSetChildExistsError, NestedSetRecursionError

from hub_erp.service.apply import apply_service_fields, seed_service

ROOT = "All Issue Types"
BILLING = "Billing (tree test)"
REFUND = "Refund (tree test)"
TECHNICAL = "Technical (tree test)"


def make_type(name, parent=ROOT, is_group=0):
	return frappe.get_doc(
		{"doctype": "Issue Type", "name": name, "parent_issue_type": parent, "is_group": is_group}
	).insert()


def bounds(name):
	return frappe.db.get_value("Issue Type", name, ["lft", "rgt"])


class TestIssueTypeTreeLive(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_issue_type_is_a_tree_with_a_root_group_and_a_second_run_changes_nothing(self):
		assert frappe.get_meta("Issue Type").is_tree
		assert frappe.db.get_value("Issue Type", ROOT, "is_group") == 1
		apply_service_fields()
		assert seed_service() == []

	def test_a_type_under_a_group_sits_inside_it(self):
		make_type(BILLING, is_group=1)
		make_type(REFUND, parent=BILLING)

		billing, refund, root = bounds(BILLING), bounds(REFUND), bounds(ROOT)
		assert billing[0] < refund[0] < refund[1] < billing[1]
		assert root[0] < billing[0] < billing[1] < root[1]

	def test_the_tree_view_lists_a_group_with_its_children(self):
		make_type(BILLING, is_group=1)
		make_type(REFUND, parent=BILLING)

		assert [
			(row.value, row.expandable) for row in get_children("Issue Type", ROOT) if row.value == BILLING
		] == [(BILLING, 1)]
		assert [(row.value, row.expandable) for row in get_children("Issue Type", BILLING)] == [(REFUND, 0)]

	def test_a_type_moved_to_another_group_leaves_the_first(self):
		make_type(BILLING, is_group=1)
		make_type(TECHNICAL, is_group=1)
		refund = make_type(REFUND, parent=BILLING)

		refund.parent_issue_type = TECHNICAL
		refund.save()

		technical, moved = bounds(TECHNICAL), bounds(REFUND)
		assert technical[0] < moved[0] < moved[1] < technical[1]

	def test_a_group_with_a_type_in_it_is_not_deleted(self):
		make_type(BILLING, is_group=1)
		make_type(REFUND, parent=BILLING)

		with self.assertRaises(NestedSetChildExistsError):
			frappe.delete_doc("Issue Type", BILLING)

	def test_a_group_is_not_moved_under_its_own_child(self):
		billing = make_type(BILLING, is_group=1)
		make_type(REFUND, parent=BILLING, is_group=1)

		billing.parent_issue_type = REFUND
		with self.assertRaises(NestedSetRecursionError):
			billing.save()

	def test_an_issue_names_a_type_in_the_tree_and_the_list_filters_on_it(self):
		make_type(BILLING, is_group=1)
		make_type(REFUND, parent=BILLING)
		issue = frappe.get_doc(
			{"doctype": "Issue", "subject": "Refund asked", "issue_types": [{"issue_type": REFUND}]}
		).insert()

		assert frappe.get_all(
			"Issue", filters=[["Case Issue Type", "issue_type", "=", REFUND]], pluck="name"
		) == [issue.name]
		assert (
			frappe.get_all("Issue", filters=[["Case Issue Type", "issue_type", "=", BILLING]], pluck="name")
			== []
		)

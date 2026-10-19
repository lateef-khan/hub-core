# License: MIT

from unittest import mock

import pytest

from hub_erp.purchasing import retired as module


class Site:
	"""The records of a site that still has the retired settings."""

	def __init__(self):
		self.records = {
			("Custom Field", "Buying Settings-reminder_role"),
			("Custom Field", "Buying Settings-reminder_recipients"),
			("Custom Field", "Buying Settings-usage_months"),
			("DocType", "Reminder Recipient"),
		}
		self.singles = {"reminder_role", "usage_months"}
		self.tables = {"Reminder Recipient"}
		self.deleted_in_order = []

	def exists(self, doctype, name):
		return (doctype, name) in self.records

	def delete_doc(self, doctype, name, force=False):
		self.records.remove((doctype, name))
		self.deleted_in_order.append(name)

	def table_exists(self, doctype):
		return doctype in self.tables

	def drop_table(self, statement):
		self.tables.discard(statement.removeprefix("DROP TABLE `tab").removesuffix("`"))

	def delete(self, table, filters):
		assert (table, filters["doctype"]) == ("Singles", "Buying Settings")
		self.singles.discard(filters["field"])


@pytest.fixture
def site():
	site = Site()
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.side_effect = site.exists
		frappe.delete_doc.side_effect = site.delete_doc
		frappe.db.delete.side_effect = site.delete
		frappe.db.table_exists.side_effect = site.table_exists
		frappe.db.sql_ddl.side_effect = site.drop_table
		yield site


def test_the_retired_fields_their_values_and_the_doctype_are_gone_and_the_rest_stays(site):
	module.remove_retired()
	assert site.records == {("Custom Field", "Buying Settings-usage_months")}
	assert site.singles == {"usage_months"}
	assert site.tables == set()


def test_the_table_field_goes_before_the_doctype_it_points_to(site):
	assert module.remove_retired() == [
		"Buying Settings-reminder_role",
		"Buying Settings-reminder_recipients",
		"Reminder Recipient",
	]


def test_a_second_run_removes_nothing(site):
	module.remove_retired()
	assert module.remove_retired() == []


def test_a_table_left_behind_without_its_doctype_is_dropped(site):
	site.records.discard(("DocType", "Reminder Recipient"))
	assert "Reminder Recipient" in module.remove_retired()
	assert site.tables == set()

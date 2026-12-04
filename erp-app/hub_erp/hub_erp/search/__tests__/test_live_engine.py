# License: MIT
"""Checks of the search engine's sub-queries (`engine.py`) on a real ERP site with MariaDB: the cut-offs the engine used
to have (50 linked customers, 1,000 documents an index leaves out, 1,000 Global Search hits, an Item index that cannot
answer, 1,000 jobs of a desk user's money search) are gone, and the database does the whole question in one query.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework mocked). On a
bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.search.__tests__.test_live_engine

The rows are written straight to the tables (`bulk_insert`), as 1,000 documents are too slow to save one by one. The tables
roll back at the end; Global Search is a MyISAM table, so its rows are deleted by hand.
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
from frappe.utils import now

from hub_erp.search import engine
from hub_erp.search.rule import SearchRule
from hub_erp.service.contractors import money

MARK = "ZQSEARCH"


def no_answer(txt, fields) -> None:
	"""An index that cannot answer, as the ERP's Item Search Index does for a text that 25,000 Items hold."""


def insert(doctype: str, rows: list[dict]) -> None:
	"""`rows` straight into the table of `doctype`, each with the standard columns the framework fills when it saves."""
	stamp = now()
	standard = {
		"owner": "Administrator",
		"modified_by": "Administrator",
		"creation": stamp,
		"modified": stamp,
		"idx": 0,
	}
	merged = [{**standard, "docstatus": 0, **row} for row in rows]
	frappe.db.bulk_insert(doctype, list(merged[0]), [tuple(row.values()) for row in merged], chunk_size=500)


def sync_global_search(doctype: str, names: list[str], content: str) -> None:
	frappe.db.bulk_insert(
		"__global_search",
		["doctype", "name", "content", "published"],
		[(doctype, name, content, 0) for name in names],
		chunk_size=500,
	)


class TestEngineLive(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	@classmethod
	def tearDownClass(cls):
		frappe.db.sql("delete from `__global_search` where name like %s", f"{MARK}%")
		super().tearDownClass()

	def test_a_task_is_found_through_the_sixty_customers_its_text_finds(self):
		customers = [f"{MARK}-C-{number:02}" for number in range(1, 61)]
		insert(
			"Customer", [{"name": name, "customer_name": f"{MARK} Alvarez {name[-2:]}"} for name in customers]
		)
		insert(
			"Task",
			[{"name": f"{MARK}-T-{name[-2:]}", "subject": "Visit", "customer": name} for name in customers],
		)

		found = engine.find("Task", f"{MARK} Alvarez", page_len=100)

		self.assertEqual(len(found), 60)
		self.assertIn(f"{MARK}-T-60", [row["name"] for row in found])

	def test_the_documents_an_index_leaves_out_are_found_however_many_share_a_start(self):
		insert(
			"Item",
			[
				{
					"name": f"{MARK}-OLD-{number:04}",
					"item_code": f"{MARK}-OLD-{number:04}",
					"item_name": "Old",
					"disabled": 1,
				}
				for number in range(1, 1002)
			],
		)

		found = engine.find("Item", f"{MARK}-OLD", page_len=2000)

		self.assertEqual(len(found), 1001)

	def test_a_word_hit_past_the_first_thousand_is_found_by_a_filtered_search(self):
		names = [f"{MARK}-W-{number:04}" for number in range(1, 1502)]
		insert(
			"Customer",
			[
				{"name": name, "customer_name": f"{MARK} Wordsmith {number}"}
				for number, name in enumerate(names)
			],
		)
		sync_global_search("Customer", names, f"Customer Name : {MARK}Wordsmith Group")
		rule = SearchRule("Customer", number=False, words=True)

		found = engine.find(
			"Customer", f"{MARK}wordsmith", [["Customer", "name", "=", names[-1]]], page_len=1, rule=rule
		)

		self.assertEqual([row["name"] for row in found], [names[-1]])

	def test_an_item_search_where_the_index_cannot_answer_reads_the_item_table_for_the_page(self):
		insert(
			"Item",
			[
				{
					"name": f"{MARK}-IT-{number:03}",
					"item_code": f"{MARK}-IT-{number:03}",
					"item_name": f"Belt {number}",
				}
				for number in range(1, 6)
			],
		)
		rule = SearchRule(
			"Item",
			number=False,
			index=f"{__name__}.no_answer",
			index_fields=("name", "item_name"),
			min_chars=3,
		)

		starts = engine.find("Item", f"{MARK}-IT-00", page_len=3, rule=rule)
		contains = engine.find("Item", "-IT-004", rule=rule)
		short = engine.find("Item", f"{MARK[:2]}", rule=rule)

		self.assertEqual(
			[row["name"] for row in starts], [f"{MARK}-IT-001", f"{MARK}-IT-002", f"{MARK}-IT-003"]
		)
		self.assertEqual([row["name"] for row in contains], [f"{MARK}-IT-004"])
		self.assertEqual(short, [])

	def test_a_desk_users_order_search_finds_the_order_of_a_job_past_the_first_thousand_jobs(self):
		insert("Customer", [{"name": f"{MARK}-K", "customer_name": f"{MARK} Kim"}])
		numbers = range(1, 1002)
		insert(
			"Task",
			[
				{"name": f"{MARK}-J-{number:04}", "subject": "Visit", "customer": f"{MARK}-K"}
				for number in numbers
			],
		)
		insert(
			"Purchase Order",
			[
				{"name": f"{MARK}-PO-{number:04}", "docstatus": 1, "per_billed": 100 if number == 1001 else 0}
				for number in numbers
			],
		)
		insert(
			"Assignment Offer",
			[
				{
					"name": f"{MARK}-AO-{number:04}",
					"reference_doctype": "Task",
					"reference_name": f"{MARK}-J-{number:04}",
					"party_type": "Supplier",
					"party": "Anyone",
					"status": "Accepted",
					"purchase_order": f"{MARK}-PO-{number:04}",
				}
				for number in numbers
			],
		)

		billed = money.records(
			"Purchase Order",
			None,
			{"docstatus": 1, "per_billed": (">=", 100)},
			condition=money.desk_order_search(f"{MARK} Kim"),
			pluck="name",
		)

		self.assertEqual(billed, [f"{MARK}-PO-1001"])

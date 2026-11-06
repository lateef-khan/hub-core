# License: MIT

import re
import sqlite3
from datetime import date, datetime, timedelta
from unittest import mock

import pytest

from hub_erp.service import customer_360, customer_history

F85 = "F85-JA-0001"
E35 = "E35-JA-0007"
JANE = "Jane Alvarez"
DAY = date(2026, 10, 5)


# The columns of each table the History reads, as on a site.
SCHEMA = {
	"Serial No": ["customer", "installation_date", "installation_note", "installed_at"],
	"Issue": ["customer", "serial_no", "opening_date", "status", "subject"],
	"RMA": ["customer", "docstatus", "posting_date", "status"],
	"RMA Item": ["parent", "parenttype", "idx", "serial_no", "rma_type", "replacement_serial_no"],
	"Serial and Batch Entry": [
		"serial_no", "voucher_type", "voucher_no", "type_of_transaction", "posting_datetime", "warehouse",
		"is_cancelled",
	],
	"Warranty Coverage": ["serial_no", "docstatus", "start_date", "coverage_item", "status"],
	"Warranty Claim": ["serial_no", "docstatus", "complaint_date", "status", "complaint"],
	"Task": [
		"serial_no", "status", "completion_status", "completed_on", "exp_start_date", "creation", "subject", "work_done",
	],
	"Maintenance Visit Purpose": ["parent", "parenttype", "idx", "serial_no", "work_done"],
	"Maintenance Visit": ["docstatus", "mntc_date", "status", "completion_status"],
}  # fmt: skip


class Row(dict):
	__getattr__ = dict.get


def stored(value):
	if isinstance(value, datetime):
		return value.isoformat(sep=" ")
	return value.isoformat() if isinstance(value, date) else value


def loaded(value):
	if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value):
		return date.fromisoformat(value)
	if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", value):
		return datetime.fromisoformat(value)
	return value


def sql_over(tables):
	"""`frappe.db.sql` over `tables`, run by SQLite: the query the code sends, as the database answers it."""

	def sql(query, values=None, as_dict=False):
		db = sqlite3.connect(":memory:")
		for table, columns in SCHEMA.items():
			db.execute(f"create table `tab{table}` (`name` text, {', '.join(f'`{c}`' for c in columns)})")
			for row in tables.get(table, []):
				db.execute(
					f"insert into `tab{table}` ({', '.join(f'`{c}`' for c in row)}) values ({', '.join('?' * len(row))})",
					[stored(value) for value in row.values()],
				)
		cursor = db.execute(
			re.sub(r"%\((\w+)\)s", r":\1", query),
			{key: stored(value) for key, value in (values or {}).items()},
		)
		names = [column[0] for column in cursor.description]
		return [Row(zip(names, map(loaded, row), strict=True)) for row in cursor.fetchall()]

	return sql


def lists_over(tables, secret=frozenset()):
	"""`frappe.get_list` (with `secret`, the documents the caller may not read) and `get_all` over `tables`: the
	`=` and `in` filters, `idx asc` and `pluck`."""

	def read(doctype, filters=None, fields=None, order_by=None, limit=0, pluck=None):
		def matches(row):
			return all(
				row.get(field) in value[1] if isinstance(value, tuple) else row.get(field) == value
				for field, value in (filters or {}).items()
			)

		rows = [row for row in tables.get(doctype, []) if row.get("name") not in secret and matches(row)]
		if order_by == "idx asc":
			rows.sort(key=lambda row: row.get("idx", 0))
		return [row[pluck] for row in rows] if pluck else [Row(row) for row in rows]

	return read


@pytest.fixture
def site():
	"""A site with the `tables` the test fills. The caller may read every DocType but those in `denied`, and every
	document but those in `secret`."""
	tables, denied, secret = {}, set(), set()
	with (
		mock.patch.object(customer_360, "customer_summary"),
		mock.patch.object(customer_360, "cint", side_effect=int),
		mock.patch.object(customer_history, "frappe") as frappe,
		mock.patch.object(customer_history, "_", side_effect=lambda text: text),
		mock.patch.object(customer_history, "shorten", side_effect=lambda text: text),
		mock.patch.object(customer_history, "coverage_detail", side_effect=lambda row: row.coverage_item),
		mock.patch.object(customer_history, "with_components", side_effect=lambda rows: rows),
	):
		frappe.db.sql.side_effect = sql_over(tables)
		frappe.get_list.side_effect = lists_over(tables, secret)
		frappe.get_all.side_effect = lists_over(tables)
		frappe.has_permission.side_effect = lambda doctype, ptype="read", doc=None: (
			doctype not in denied and doc not in secret
		)
		yield mock.Mock(tables=tables, denied=denied, secret=secret)


def every_page(length):
	"""The rows of every page, each page asked for from where the one before ended, and the length of each page."""
	pages = [customer_360.history_page(JANE, 0, length)]
	while pages[-1]["next_start"] is not None:
		pages.append(customer_360.history_page(JANE, pages[-1]["next_start"], length))
	return [row for page in pages for row in page["rows"]], [len(page["rows"]) for page in pages]


def a_customer_with_every_source(tables):
	tables["Serial No"] = [
		{"name": F85, "customer": JANE, "installation_date": date(2026, 8, 1), "installation_note": "IN-1"},
		{"name": E35, "customer": JANE},
		{"name": "SOLD-ON", "customer": "Bob"},
	]
	tables["Issue"] = [
		{"name": "ISS-L1", "customer": JANE, "opening_date": DAY, "status": "Open", "subject": "Noise"},
		{"name": "ISS-U1", "customer": JANE, "serial_no": F85, "opening_date": DAY, "status": "Open"},
		{"name": "ISS-BOB", "customer": "Bob", "serial_no": "SOLD-ON", "opening_date": DAY},
	]
	tables["RMA"] = [
		{"name": "RMA-L", "customer": JANE, "docstatus": 0, "posting_date": DAY, "status": "Draft"},
		{"name": "RMA-U", "customer": JANE, "docstatus": 1, "posting_date": DAY, "status": "Completed"},
		{"name": "RMA-X", "customer": JANE, "docstatus": 2, "posting_date": DAY, "status": "Cancelled"},
		{"name": "RMA-BOB", "customer": "Bob", "docstatus": 0, "posting_date": DAY, "status": "Draft"},
	]
	tables["RMA Item"] = [
		{"parent": "RMA-U", "parenttype": "RMA", "serial_no": F85, "rma_type": "Repair"},
		{"parent": "RMA-U", "parenttype": "RMA", "serial_no": "SN-OLD", "replacement_serial_no": E35},
	]
	tables["Serial and Batch Entry"] = [
		{"name": "SBE-1", "serial_no": E35, "voucher_type": "Purchase Receipt", "voucher_no": "PR-1",
			"type_of_transaction": "Inward", "posting_datetime": datetime(2026, 7, 23, 9, 0), "is_cancelled": 0},
		{"name": "SBE-2", "serial_no": F85, "voucher_type": "Delivery Note", "voucher_no": "DN-1",
			"type_of_transaction": "Outward", "posting_datetime": datetime(2026, 7, 23, 10, 0), "is_cancelled": 0},
		{"name": "SBE-3", "serial_no": F85, "voucher_type": "Delivery Note", "voucher_no": "DN-SECRET",
			"type_of_transaction": "Outward", "posting_datetime": datetime(2026, 7, 23, 11, 0), "is_cancelled": 0},
		{"name": "SBE-4", "serial_no": F85, "voucher_type": "Delivery Note", "voucher_no": "DN-SECRET-2",
			"type_of_transaction": "Outward", "posting_datetime": datetime(2026, 7, 23, 12, 0), "is_cancelled": 0},
	]  # fmt: skip
	tables["Warranty Coverage"] = [
		{
			"name": "WC-1",
			"serial_no": F85,
			"docstatus": 1,
			"start_date": date(2026, 7, 23),
			"coverage_item": "Plan",
		}
	]
	tables["Warranty Claim"] = [
		{
			"name": "WCL-1",
			"serial_no": F85,
			"docstatus": 0,
			"complaint_date": date(2026, 10, 6),
			"status": "Open",
		}
	]
	tables["Task"] = [
		{"name": "T-1", "serial_no": E35, "status": "Completed", "completed_on": DAY, "subject": "Done"},
		{"name": "T-2", "serial_no": E35, "status": "Open", "exp_start_date": DAY, "subject": "Planned"},
		{
			"name": "T-3",
			"serial_no": F85,
			"status": "Open",
			"creation": datetime(2026, 10, 5, 8, 0),
			"subject": "Made",
		},
		{"name": "T-4", "serial_no": F85, "status": "Cancelled", "completed_on": DAY},
	]
	tables["Maintenance Visit Purpose"] = [
		{"parent": "MV-1", "parenttype": "Maintenance Visit", "serial_no": F85, "work_done": "Belt"},
		{"parent": "MV-1", "parenttype": "Maintenance Visit", "serial_no": E35, "work_done": "Motor"},
	]
	tables["Maintenance Visit"] = [{"name": "MV-1", "docstatus": 1, "mntc_date": DAY, "status": "Submitted"}]


# Newest day first; within a day the later source of a unit's life first, the customer's returns and cases with no unit
# last; the units of one document by Serial No.
EVERY_EVENT = [
	("Warranty Claim", "WCL-1", F85),
	("Maintenance Visit", "MV-1", E35),
	("Maintenance Visit", "MV-1", F85),
	("Visit", "T-1", E35),
	("Visit", "T-2", E35),
	("Visit", "T-3", F85),
	("RMA", "RMA-U", E35),
	("RMA", "RMA-U", F85),
	("Issue", "ISS-U1", F85),
	("Issue", "ISS-L1", None),
	("RMA", "RMA-L", None),
	("Installed", "IN-1", F85),
	("Coverage", "WC-1", F85),
	("Stock Out", "DN-1", F85),
	("Stock In", "PR-1", E35),
]


@pytest.mark.parametrize("length", [1, 2, 3, 20])
def test_every_page_starts_right_after_the_last_across_all_the_sources(site, length):
	a_customer_with_every_source(site.tables)
	site.secret.update({"DN-SECRET", "DN-SECRET-2"})

	rows, lengths = every_page(length)

	assert [(row["kind"], row["name"], row["serial_no"]) for row in rows] == EVERY_EVENT
	assert all(size == length for size in lengths[:-1])


def test_a_return_shows_under_each_unit_it_sends_back_or_replaces(site):
	a_customer_with_every_source(site.tables)

	rows, _lengths = every_page(20)

	assert [(row["serial_no"], row["detail"]) for row in rows if row["name"] == "RMA-U"] == [
		(E35, "Replaces SN-OLD"),
		(F85, "Repair"),
	]


def test_a_customer_with_more_than_40_cases_that_name_no_unit_sees_every_one(site):
	site.tables["Issue"] = [
		{"name": f"ISS-{n:02}", "customer": JANE, "opening_date": DAY - timedelta(days=n), "status": "Open"}
		for n in range(1, 46)
	]

	rows, lengths = every_page(20)

	assert [row["name"] for row in rows] == [f"ISS-{n:02}" for n in range(1, 46)]
	assert lengths == [20, 20, 5]


def test_a_caller_who_may_not_read_units_sees_the_customers_cases_and_returns_only(site):
	a_customer_with_every_source(site.tables)
	site.denied.add("Serial No")

	rows, _lengths = every_page(20)

	assert [(row["kind"], row["name"], row["serial_no"]) for row in rows] == [
		("Issue", "ISS-L1", None),
		("RMA", "RMA-U", None),
		("RMA", "RMA-L", None),
	]


def test_a_customer_with_no_events_has_one_empty_last_page(site):
	assert customer_360.history_page(JANE) == {"rows": [], "next_start": None}

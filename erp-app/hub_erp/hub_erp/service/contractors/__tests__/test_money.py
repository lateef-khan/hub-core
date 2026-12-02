# License: MIT
"""The Purchase Orders and Purchase Invoices of the people the ERP's portal shows the two rows to. The rights are the point:
each call is tried as a person who is shown neither row, as a Supplier user (contractor or not) asking for another
company's money, as that user with their own, and as a desk user, on a small fake database. The ERP's own functions
(`get_parents_for_user`, `has_website_permission`, `is_website_user`) are the only things faked by name; the real ones run in the release
prod-copy test."""

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.access import choices
from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import Condition, Query, QueryBuilder, full_text_match, like
from hub_erp.service.contractors import contractor_user, money_viewer
from hub_erp.service.contractors import money as module


class Denied(Exception):
	pass


class Invalid(Exception):
	pass


def throw(message, exc=Exception):
	raise exc(message)


class Row(dict):
	"""A row of `frappe.get_all`: a dict that reads as attributes too."""

	__getattr__ = dict.__getitem__


def is_match(row, field, operator, operand):
	have = row.get(field)
	if operator == "in":
		return have in operand
	if operator == "like":
		return like(have, operand)
	if operator == "is":
		return (operand == "set") == bool(have)
	if operator == "=":
		return have == operand
	if operator == "!=":
		return have != operand
	return {"<": have < operand, "<=": have <= operand, ">": have > operand, ">=": have >= operand}[operator]


def matches(row, filters):
	"""Whether `row` passes `filters`: a dict, or filter rows `[doctype, field, operator, value]` and the query builder's
	conditions the search adds."""
	if isinstance(filters, list) and not all(
		each.holds(row) for each in filters if isinstance(each, Condition)
	):
		return False

	pairs = (
		[
			(field, wanted if isinstance(wanted, tuple) else ("=", wanted))
			for field, wanted in (filters or {}).items()
		]
		if isinstance(filters, dict) or not filters
		else [(each[1], (each[2], each[3])) for each in filters if not isinstance(each, Condition)]
	)
	for field, (operator, operand) in pairs:
		if not is_match(row, field, operator, operand):
			return False
	return True


def order(
	name,
	supplier="Acme Repair",
	docstatus=1,
	status="To Receive and Bill",
	per_billed=0,
	total=145,
	day="2026-11-03",
	**values,
):
	return Row(
		name=name,
		supplier=supplier,
		docstatus=docstatus,
		status=status,
		per_billed=per_billed,
		transaction_date=date.fromisoformat(day),
		grand_total=total,
		rounded_total=0,
		disable_rounded_total=0,
		currency="USD",
		creation=name,
		**values,
	)


def invoice(
	name,
	supplier="Acme Repair",
	docstatus=1,
	status="Unpaid",
	owed=175,
	total=175,
	day="2026-10-28",
	**values,
):
	return Row(
		name=name,
		supplier=supplier,
		docstatus=docstatus,
		status=status,
		outstanding_amount=owed,
		grand_total=total,
		rounded_total=0,
		disable_rounded_total=0,
		currency="USD",
		posting_date=date.fromisoformat(day),
		due_date=date.fromisoformat(values.pop("due", "2026-12-03")),
		creation=name,
		**values,
	)


@pytest.fixture
def site():
	"""Acme Repair is the person's contractor and Bolt Service another. Acme has the orders PO-1 (to bill, job T1, Dana
	Ortiz), PO-2 (billed, job T2, Ann Cole), PO-4 (a draft) and PO-5 (cancelled). Bolt has PO-3. Acme's invoices:
	PINV-1 (paid, of PO-2, by the check on PE-1), PINV-2 (unpaid, of PO-1), PINV-3 (unpaid, of no order), PINV-4 (a
	draft), PINV-6 (overdue, of no order) and PINV-7 (paid by a Journal Entry). Bolt has PINV-5. PE-1 also pays PINV-6
	and one of Bolt's invoices, which is how a wrong rule would leak."""
	tables = {
		"Purchase Order": [
			order("PO-1"),
			order("PO-2", status="Completed", per_billed=100, total=345, day="2026-10-28"),
			order("PO-3", supplier="Bolt Service"),
			order("PO-4", docstatus=0),
			order("PO-5", docstatus=2),
		],
		"Assignment Offer": [
			Row(
				reference_doctype="Task",
				reference_name="T1",
				party_type="Supplier",
				party="Acme Repair",
				status="Accepted",
				purchase_order="PO-1",
				creation="1",
			),
			Row(
				reference_doctype="Task",
				reference_name="T2",
				party_type="Supplier",
				party="Acme Repair",
				status="Accepted",
				purchase_order="PO-2",
				creation="2",
			),
			Row(
				reference_doctype="Task",
				reference_name="T3",
				party_type="Supplier",
				party="Bolt Service",
				status="Accepted",
				purchase_order="PO-3",
				creation="3",
			),
		],
		"Task": [
			Row(
				name="T1",
				customer="CUST-1",
				item_code="TR50",
				serial_no="SN-10",
				contractor="Acme Repair",
				exp_start_date="2026-11-03 09:00:00",
			),
			Row(
				name="T2",
				customer="CUST-2",
				item_code="EL20",
				serial_no="SN-20",
				contractor="Acme Repair",
				exp_start_date="2026-10-28 09:00:00",
			),
			Row(
				name="T3",
				customer="CUST-3",
				item_code="TR50",
				serial_no="SN-30",
				contractor="Bolt Service",
				exp_start_date="2026-11-03 09:00:00",
			),
		],
		"Customer": [
			Row(name="CUST-1", customer_name="Dana Ortiz"),
			Row(name="CUST-2", customer_name="Ann Cole"),
			Row(name="CUST-3", customer_name="Ray Kim"),
		],
		"Item": [
			Row(name="TR50", item_name="Treadmill TR-50"),
			Row(name="EL20", item_name="Elliptical EL-20"),
		],
		"Purchase Invoice": [
			invoice("PINV-1", status="Paid", owed=0, total=145, day="2026-10-14"),
			invoice("PINV-2", due="2026-12-03"),
			invoice("PINV-3", owed=60, total=60, day="2026-10-25", due="2026-11-25"),
			invoice("PINV-4", docstatus=0, status="Draft"),
			invoice("PINV-5", supplier="Bolt Service"),
			invoice("PINV-6", status="Overdue", owed=50, total=50, day="2026-09-01", due="2026-10-01"),
			invoice("PINV-7", status="Paid", owed=0, total=70, day="2026-10-01"),
		],
		"Purchase Invoice Item": [
			Row(
				parent="PINV-1",
				purchase_order="PO-2",
				item_name="Visit fee",
				qty=1,
				rate=85,
				amount=85,
				idx=1,
				cost_center="MAIN",
			),
			Row(
				parent="PINV-1",
				purchase_order="PO-2",
				item_name="Labor hour",
				qty=1,
				rate=60,
				amount=60,
				idx=2,
				cost_center="MAIN",
			),
			Row(
				parent="PINV-2",
				purchase_order="PO-1",
				item_name="Visit fee",
				qty=1,
				rate=175,
				amount=175,
				idx=1,
			),
			Row(parent="PINV-3", purchase_order=None, item_name="Parking", qty=1, rate=60, amount=60, idx=1),
			Row(
				parent="PINV-5",
				purchase_order="PO-3",
				item_name="Visit fee",
				qty=1,
				rate=175,
				amount=175,
				idx=1,
			),
		],
		"Purchase Order Item": [
			Row(parent="PO-1", item_name="Visit fee", qty=1, rate=145, amount=145, idx=1),
			Row(parent="PO-2", item_name="Visit fee", qty=1, rate=85, amount=85, idx=1),
			Row(parent="PO-2", item_name="Labor hour", qty=4, rate=65, amount=260, idx=2),
			Row(parent="PO-3", item_name="Visit fee", qty=1, rate=145, amount=145, idx=1),
		],
		"Payment Entry": [
			Row(
				name="PE-1",
				docstatus=1,
				payment_type="Pay",
				party_type="Supplier",
				party="Acme Repair",
				posting_date=date.fromisoformat("2026-10-30"),
				reference_no="10233",
				paid_amount=375,
			),
			Row(
				name="PE-2",
				docstatus=0,
				payment_type="Pay",
				party_type="Supplier",
				party="Acme Repair",
				posting_date=date.fromisoformat("2026-11-01"),
				reference_no="99999",
				paid_amount=60,
			),
		],
		"Payment Entry Reference": [
			Row(
				parent="PE-1",
				reference_doctype="Purchase Invoice",
				reference_name="PINV-1",
				allocated_amount=145,
			),
			Row(
				parent="PE-1",
				reference_doctype="Purchase Invoice",
				reference_name="PINV-6",
				allocated_amount=50,
			),
			Row(
				parent="PE-1",
				reference_doctype="Purchase Invoice",
				reference_name="PINV-5",
				allocated_amount=180,
			),
			Row(parent="PE-1", reference_doctype="Purchase Order", reference_name="PO-1", allocated_amount=0),
			Row(
				parent="PE-2",
				reference_doctype="Purchase Invoice",
				reference_name="PINV-3",
				allocated_amount=60,
			),
		],
	}
	asked = []

	def get_all(
		doctype,
		filters=None,
		or_filters=None,
		fields=None,
		pluck=None,
		order_by=None,
		limit_start=0,
		limit_page_length=None,
		as_list=False,
		by_rights=False,
		run=True,
		**kwargs,
	):
		rows = [row for row in tables[doctype] if matches(row, filters)]
		if by_rights:
			rows = [row for row in rows if row.get("name") not in hidden]
		if or_filters:
			rows = [row for row in rows if any(is_match(row, f, o, v) for _doctype, f, o, v in or_filters)]
		if not run:
			return Query(lambda: [row.get((fields or ["name"])[0]) for row in rows])

		asked.append(doctype)
		if order_by:
			field, direction = order_by.split(",")[0].split()
			rows = sorted(
				rows, key=lambda row: (row.get(field), row.get("name") or ""), reverse=direction == "desc"
			)
		if limit_page_length is not None:
			rows = rows[limit_start : limit_start + limit_page_length]
		if fields and isinstance(fields[0], dict):
			# An aggregate field, `{"SUM": field, "as": alias}`: one row, None when no row matched, as SQL's SUM gives.
			((_function, field), (_as, alias)) = fields[0].items()
			return [Row({alias: sum(row[field] for row in rows) if rows else None})]
		if pluck:
			return [row[pluck] for row in rows]
		if as_list:
			return [tuple(row[field] for field in fields) for row in rows]
		return [Row({field: row.get(field) for field in fields}) for row in rows] if fields else rows

	def get_value(doctype, name, fields, as_dict=False, **kwargs):
		found = next((row for row in tables[doctype] if row["name"] == name), None)
		if not found:
			return None
		return Row({field: found.get(field) for field in fields})

	def get_doc(doctype, name):
		row = next(row for row in tables[doctype] if row["name"] == name)
		child = {"Purchase Invoice": "Purchase Invoice Item", "Purchase Order": "Purchase Order Item"}[
			doctype
		]
		items = [item for item in tables[child] if item["parent"] == name]
		return SimpleNamespace(**row, items=[SimpleNamespace(**item) for item in items], doctype=doctype)

	def get_list(doctype, **kwargs):
		"""`frappe.get_list`: what `get_all` finds, less the documents the caller's own rights hide. A caller with no right on
		the DocType is refused, as the framework refuses them."""
		if doctype in no_right:
			raise Denied(f"No permission for {doctype}")
		return get_all(doctype, by_rights=True, **kwargs)

	readable = mock.Mock(return_value=True)
	hidden = set()
	no_right = set()
	parents = ["Acme Repair", "Not A Contractor"]
	who = SimpleNamespace(user="sam@acme.example", roles=["Supplier"], user_type="Website User")
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(money_viewer, "frappe") as session,
		mock.patch.object(money_viewer, "_", side_effect=lambda text: text),
		# The role of the rows comes from the role table, with no company app's row.
		mock.patch.object(choices, "frappe") as role_table,
		mock.patch.object(choices, "hook_functions", return_value=[]),
		# The ERP's own rule: a website user is a user whose type is Website User.
		mock.patch.object(
			money_viewer, "is_website_user", side_effect=lambda: who.user_type == "Website User"
		),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "cint", side_effect=lambda value: int(value or 0)),
		mock.patch.object(module, "today", return_value="2026-11-06"),
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value)[:10])),
		mock.patch.object(module, "get_parents_for_user", side_effect=lambda parenttype: list(parents)),
		mock.patch.object(contractor_user, "contractors_of", return_value=["Acme Repair"]) as companies,
		mock.patch.object(module.field_jobs, "frappe", frappe),
		mock.patch.object(engine, "frappe", frappe),
		mock.patch.object(engine, "Match", full_text_match),
		mock.patch.object(module.phone_visit, "PAGE_SIZE", 2),
	):
		frappe.PermissionError = Denied
		frappe.ValidationError = Invalid
		frappe.throw.side_effect = throw
		frappe.get_all.side_effect = get_all
		frappe.get_list.side_effect = get_list
		frappe.db.get_value.side_effect = get_value
		frappe.qb = QueryBuilder(lambda table: [] if table == "__global_search" else tables.get(table, []))
		frappe.db.get_default.return_value = "USD"
		frappe.get_doc.side_effect = get_doc
		# Global Search holds nothing here: the search finds by the start of a value.
		frappe.db.sql.return_value = []
		frappe.has_website_permission = readable
		frappe.has_permission.side_effect = lambda doctype, ptype=None, **kwargs: doctype not in no_right
		session.PermissionError = Denied
		session.throw.side_effect = throw
		session.session.user = who.user
		role_table.local = mock.Mock(**{choices.REQUEST_KEY: None})
		role_table.get_roles.side_effect = lambda user=None: who.roles
		yield SimpleNamespace(
			frappe=frappe,
			tables=tables,
			companies=companies,
			readable=readable,
			asked=asked,
			hidden=hidden,
			no_right=no_right,
			parents=parents,
			who=who,
		)


def names(rows):
	return [row["name"] for row in rows]


CALLS = {
	"my_orders": lambda: module.my_orders(),
	"my_invoices": lambda: module.my_invoices(),
	"invoice_totals": lambda: module.invoice_totals(),
	"get_invoice": lambda: module.get_invoice("PINV-1"),
	"get_order": lambda: module.get_order("PO-1"),
}


NOT_FOR_YOU = "Purchase Orders and Purchase Invoices are for suppliers. Ask the office if you need access."


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize(
	("user", "roles"),
	[("sam@acme.example", ["Customer"]), ("sam@acme.example", []), ("Guest", ["Guest"])],
	ids=["a Customer", "a person with no portal role", "a guest"],
)
def test_a_person_who_is_shown_neither_portal_row_is_refused_before_any_money_is_read(
	site, call, user, roles
):
	"""The ERP shows the two rows to the Supplier role. A person with it who works for no contractor is not refused."""
	site.companies.return_value = []
	site.who.user, site.who.roles = user, roles

	with pytest.raises(Denied, match=NOT_FOR_YOU):
		CALLS[call]()

	assert site.asked == []
	site.frappe.get_doc.assert_not_called()


# Purchase Orders


def test_the_orders_to_bill_are_the_submitted_orders_of_the_callers_contractor_that_are_not_fully_billed(
	site,
):
	answer = module.my_orders()

	assert names(answer["orders"]) == ["PO-1"]
	assert answer["has_more"] is False


def test_an_order_row_has_the_job_the_visit_day_the_amount_and_how_much_is_billed(site):
	row = module.my_orders()["orders"][0]

	assert row == {
		"name": "PO-1",
		"transaction_date": date(2026, 11, 3),
		"amount": 145,
		"currency": "USD",
		"per_billed": 0,
		"job": {
			"task": "T1",
			"customer_name": "Dana Ortiz",
			"unit": "Treadmill TR-50",
			"visit_day": date(2026, 11, 3),
		},
	}


def test_a_closed_or_on_hold_order_is_not_to_bill(site):
	site.tables["Purchase Order"].extend(
		[order("PO-6", status="Closed", day="2026-11-02"), order("PO-7", status="On Hold", day="2026-11-01")]
	)

	assert names(module.my_orders()["orders"]) == ["PO-1"]


def test_the_billed_tab_has_the_fully_billed_orders(site):
	assert names(module.my_orders("billed")["orders"]) == ["PO-2"]


def test_an_order_that_follows_a_rounded_total_shows_the_rounded_total(site):
	site.tables["Purchase Order"][0].update(rounded_total=150, grand_total=149.6)

	assert module.my_orders()["orders"][0]["amount"] == 150


def test_the_customer_of_a_job_the_office_took_away_is_left_out(site):
	site.tables["Task"][0]["contractor"] = "Bolt Service"

	job = module.my_orders()["orders"][0]["job"]

	assert job["task"] == "T1"
	assert job["customer_name"] is None
	assert job["unit"] == "Treadmill TR-50"


def test_the_orders_are_searched_by_their_number_and_by_the_customer_serial_or_number_of_the_job(site):
	site.tables["Purchase Order"].append(order("PO-6", day="2026-11-02"))

	assert names(module.my_orders(search="PO-6")["orders"]) == ["PO-6"]
	assert names(module.my_orders(search="dana")["orders"]) == ["PO-1"]
	assert names(module.my_orders(search="SN-10")["orders"]) == ["PO-1"]
	assert names(module.my_orders(search="T1")["orders"]) == ["PO-1"]


def test_the_middle_of_a_number_finds_no_order_or_invoice(site):
	site.tables["Purchase Order"].append(order("PO-6", day="2026-11-02"))

	assert names(module.my_orders(search="O-6")["orders"]) == []
	assert names(module.my_invoices("all", search="INV-7")["invoices"]) == []


def test_a_job_the_office_took_away_is_found_only_by_its_number(site):
	site.tables["Task"][0]["contractor"] = "Bolt Service"

	assert names(module.my_orders(search="dana")["orders"]) == []
	assert names(module.my_orders(search="SN-10")["orders"]) == []
	assert names(module.my_invoices("all", search="dana")["invoices"]) == []
	assert names(module.my_orders(search="T1")["orders"]) == ["PO-1"]


def test_the_orders_come_a_page_at_a_time_with_the_next_page_flagged(site):
	site.tables["Purchase Order"].extend([order("PO-6", day="2026-11-02"), order("PO-7", day="2026-11-01")])

	first = module.my_orders()
	second = module.my_orders(start=2)

	assert (names(first["orders"]), first["has_more"]) == (["PO-1", "PO-6"], True)
	assert (names(second["orders"]), second["has_more"]) == (["PO-7"], False)


# Purchase Invoices


def test_a_draft_a_cancelled_invoice_and_another_companys_invoice_are_not_listed(site):
	site.tables["Purchase Invoice"].append(invoice("PINV-8", docstatus=2, status="Cancelled"))

	answer = module.my_invoices("all", start=0)
	more = module.my_invoices("all", start=2)
	rest = module.my_invoices("all", start=4)

	listed = names(answer["invoices"]) + names(more["invoices"]) + names(rest["invoices"])
	assert sorted(listed) == ["PINV-1", "PINV-2", "PINV-3", "PINV-6", "PINV-7"]


def test_the_not_paid_tab_has_the_invoices_with_money_owed_and_the_paid_tab_the_paid_ones(site):
	unpaid = module.my_invoices("not_paid")
	paid = module.my_invoices("paid")

	assert names(unpaid["invoices"]) == ["PINV-2", "PINV-3"]
	assert unpaid["has_more"] is True
	assert names(paid["invoices"]) == ["PINV-1", "PINV-7"]
	assert paid["has_more"] is False


def test_an_invoice_row_has_its_job_dates_amount_status_and_the_check_that_paid_it(site):
	row = module.my_invoices("paid")["invoices"][0]

	assert row == {
		"name": "PINV-1",
		"posting_date": date(2026, 10, 14),
		"due_date": date(2026, 12, 3),
		"amount": 145,
		"outstanding_amount": 0,
		"currency": "USD",
		"status": "Paid",
		"paid_on": date(2026, 10, 30),
		"check_no": "10233",
		"job": {
			"task": "T2",
			"customer_name": "Ann Cole",
			"unit": "Elliptical EL-20",
			"visit_day": date(2026, 10, 28),
		},
	}


def test_an_invoice_of_no_order_has_no_job(site):
	row = next(row for row in module.my_invoices("not_paid")["invoices"] if row["name"] == "PINV-3")

	assert row["job"] is None


def test_an_invoice_paid_by_a_journal_entry_shows_no_date_and_no_check(site):
	row = next(row for row in module.my_invoices("paid")["invoices"] if row["name"] == "PINV-7")

	assert (row["status"], row["paid_on"], row["check_no"]) == ("Paid", None, None)


def test_a_payment_that_is_a_draft_is_not_read_as_a_payment(site):
	row = next(row for row in module.my_invoices("not_paid")["invoices"] if row["name"] == "PINV-3")

	assert (row["paid_on"], row["check_no"]) == (None, None)


def test_the_invoices_are_searched_by_their_number_and_by_the_job_of_their_order(site):
	assert names(module.my_invoices("all", search="PINV-7")["invoices"]) == ["PINV-7"]
	assert names(module.my_invoices("all", search="ann cole")["invoices"]) == ["PINV-1"]
	assert names(module.my_invoices("all", search="T1")["invoices"]) == ["PINV-2"]


def test_the_totals_are_what_is_owed_what_is_late_and_what_was_paid_in_the_last_30_days(site):
	assert module.invoice_totals() == {
		"not_paid": 285,
		"overdue": 50,
		"paid_last_30_days": 195,
		"currency": "USD",
	}


def test_the_totals_leave_out_another_companys_invoices_and_payments(site):
	site.tables["Purchase Invoice"][4].update(outstanding_amount=900, due_date=date(2026, 9, 1))

	totals = module.invoice_totals()

	assert (totals["not_paid"], totals["overdue"], totals["paid_last_30_days"]) == (285, 50, 195)


# One invoice


def test_an_invoice_opens_with_its_lines_its_job_and_its_payment(site):
	answer = module.get_invoice("PINV-1")

	assert answer == {
		"name": "PINV-1",
		"status": "Paid",
		"posting_date": date(2026, 10, 14),
		"due_date": date(2026, 12, 3),
		"amount": 145,
		"outstanding_amount": 0,
		"currency": "USD",
		"lines": [
			{"item_name": "Visit fee", "qty": 1, "rate": 85, "amount": 85},
			{"item_name": "Labor hour", "qty": 1, "rate": 60, "amount": 60},
		],
		"job": {
			"task": "T2",
			"customer_name": "Ann Cole",
			"unit": "Elliptical EL-20",
			"visit_day": date(2026, 10, 28),
			"purchase_order": "PO-2",
		},
		"payments": [
			{
				"payment": "PE-1",
				"paid_on": date(2026, 10, 30),
				"check_no": "10233",
				"amount": 375,
				"also_pays": ["PINV-6"],
			}
		],
	}


def test_a_payment_split_by_payment_term_is_one_payment_of_the_invoice(site):
	references = site.tables["Payment Entry Reference"]
	references[0]["allocated_amount"] = 100
	references[1]["allocated_amount"] = 30
	references.extend(
		[
			Row(
				parent="PE-1",
				reference_doctype="Purchase Invoice",
				reference_name="PINV-1",
				allocated_amount=45,
			),
			Row(
				parent="PE-1",
				reference_doctype="Purchase Invoice",
				reference_name="PINV-6",
				allocated_amount=20,
			),
		]
	)

	payments = module.get_invoice("PINV-1")["payments"]

	assert [(payment["payment"], payment["also_pays"]) for payment in payments] == [("PE-1", ["PINV-6"])]
	assert module.invoice_totals()["paid_last_30_days"] == 195


def test_an_invoice_of_no_order_has_no_job_on_its_page(site):
	assert module.get_invoice("PINV-3")["job"] is None


@pytest.mark.parametrize("name", ["PINV-5", "PINV-4", "PINV-NOT-THERE"])
def test_another_companys_invoice_a_draft_and_one_that_is_not_there_get_the_same_refusal_and_no_payment_is_read(
	site, name
):
	with pytest.raises(Denied, match="This invoice is not yours."):
		module.get_invoice(name)

	site.frappe.get_doc.assert_not_called()
	assert "Payment Entry" not in site.asked
	assert "Payment Entry Reference" not in site.asked


def test_an_invoice_that_erpnexts_own_rule_does_not_let_the_person_read_is_refused(site):
	site.readable.return_value = False

	with pytest.raises(Denied, match="This invoice is not yours."):
		module.get_invoice("PINV-1")

	assert "Payment Entry" not in site.asked


# One Purchase Order, for its page


def test_an_order_page_has_its_lines_its_job_and_the_invoices_that_bill_it(site):
	assert module.get_order("PO-2") == {
		"name": "PO-2",
		"status": "Completed",
		"transaction_date": date(2026, 10, 28),
		"amount": 345,
		"currency": "USD",
		"per_billed": 100,
		"lines": [
			{"item_name": "Visit fee", "qty": 1, "rate": 85, "amount": 85},
			{"item_name": "Labor hour", "qty": 4, "rate": 65, "amount": 260},
		],
		"job": {
			"task": "T2",
			"customer_name": "Ann Cole",
			"unit": "Elliptical EL-20",
			"visit_day": date(2026, 10, 28),
		},
		"invoices": ["PINV-1"],
	}


def test_an_order_page_names_only_the_invoices_the_person_may_read(site):
	"""A draft invoice and another company's invoice that name the order are left out."""
	site.tables["Purchase Invoice Item"].extend(
		[
			Row(
				parent="PINV-4", purchase_order="PO-1", item_name="Visit fee", qty=1, rate=1, amount=1, idx=1
			),
			Row(
				parent="PINV-5", purchase_order="PO-1", item_name="Visit fee", qty=1, rate=1, amount=1, idx=2
			),
		]
	)

	assert module.get_order("PO-1")["invoices"] == ["PINV-2"]


def test_an_order_of_no_job_has_no_job_on_its_page(site):
	site.tables["Purchase Order"].append(order("PO-8"))

	assert module.get_order("PO-8")["job"] is None


@pytest.mark.parametrize("name", ["PO-3", "PO-4", "PO-5", "PO-NOT-THERE"])
def test_another_companys_order_a_draft_a_cancelled_one_and_one_not_there_get_the_same_refusal(site, name):
	with pytest.raises(Denied, match="This purchase order is not yours."):
		module.get_order(name)

	site.frappe.get_doc.assert_not_called()


def test_an_order_that_erpnexts_own_rule_does_not_let_the_person_read_is_refused(site):
	site.readable.return_value = False

	with pytest.raises(Denied, match="This purchase order is not yours."):
		module.get_order("PO-1")


# A person on a contractor Supplier and on a Supplier that is no contractor


def test_a_contractor_user_also_on_a_supplier_that_is_no_contractor_reads_that_suppliers_money_too(site):
	"""The pages replace the ERP's for the person, so they show what the ERP showed: the orders and invoices of every
	Supplier whose Portal Users hold them. Not A Contractor's lines have no job."""
	site.tables["Purchase Order"].append(order("PO-9", supplier="Not A Contractor", day="2026-11-05"))
	site.tables["Purchase Invoice"].append(invoice("PINV-8", supplier="Not A Contractor", day="2026-11-05"))
	site.tables["Purchase Invoice Item"].append(
		Row(parent="PINV-8", purchase_order="PO-9", item_name="Belt", qty=1, rate=175, amount=175, idx=1)
	)
	site.tables["Purchase Order Item"].append(
		Row(parent="PO-9", item_name="Belt", qty=1, rate=145, amount=145, idx=1)
	)

	orders = module.my_orders()["orders"]
	invoices = module.my_invoices("all", search="PINV-8")["invoices"]

	assert names(orders) == ["PO-9", "PO-1"]
	assert orders[0]["job"] is None
	assert orders[1]["job"]["task"] == "T1"
	assert [(row["name"], row["job"]) for row in invoices] == [("PINV-8", None)]
	assert module.get_order("PO-9")["invoices"] == ["PINV-8"]
	assert module.get_invoice("PINV-8")["job"] is None

	with pytest.raises(Denied, match="This purchase order is not yours."):
		module.get_order("PO-3")
	with pytest.raises(Denied, match="This invoice is not yours."):
		module.get_invoice("PINV-5")


# A Supplier user who is no contractor


@pytest.fixture
def plain_supplier(site):
	"""Sam works for Plain Supply, which is no contractor: it has the order PO-9 and the invoice PINV-8 (of PO-9)."""
	site.companies.return_value = []
	site.parents[:] = ["Plain Supply"]
	site.tables["Purchase Order"].append(order("PO-9", supplier="Plain Supply", day="2026-11-05"))
	site.tables["Purchase Order Item"].append(
		Row(parent="PO-9", item_name="Belt", qty=1, rate=145, amount=145, idx=1)
	)
	site.tables["Purchase Invoice"].append(invoice("PINV-8", supplier="Plain Supply", day="2026-11-05"))
	site.tables["Purchase Invoice Item"].append(
		Row(parent="PINV-8", purchase_order="PO-9", item_name="Belt", qty=1, rate=175, amount=175, idx=1)
	)

	return site


def test_a_supplier_user_who_is_no_contractor_reads_their_own_orders_and_invoices_with_no_job(plain_supplier):
	orders = module.my_orders()["orders"]
	invoices = module.my_invoices("all")["invoices"]

	assert [(row["name"], row["job"]) for row in orders] == [("PO-9", None)]
	assert [(row["name"], row["job"]) for row in invoices] == [("PINV-8", None)]
	assert module.get_order("PO-9")["invoices"] == ["PINV-8"]
	assert module.get_invoice("PINV-8")["job"] is None
	assert module.invoice_totals()["not_paid"] == 175


def test_a_supplier_user_who_is_no_contractor_is_refused_another_suppliers_order_and_invoice(plain_supplier):
	with pytest.raises(Denied, match="This purchase order is not yours."):
		module.get_order("PO-1")
	with pytest.raises(Denied, match="This invoice is not yours."):
		module.get_invoice("PINV-2")


# A Supplier user whose Supplier is no longer a contractor


def test_a_supplier_the_office_took_out_of_the_contractors_shows_its_money_but_no_job(site):
	"""Acme Repair was disabled or moved out of the contractor group: its orders and invoices stay the ERP's, its jobs are
	Hub Core's and are no longer shown or found."""
	site.companies.return_value = []

	assert [(row["name"], row["job"]) for row in module.my_orders()["orders"]] == [("PO-1", None)]
	assert [(row["name"], row["job"]) for row in module.my_invoices("paid")["invoices"]] == [
		("PINV-1", None),
		("PINV-7", None),
	]
	assert module.get_order("PO-2")["job"] is None
	assert module.get_invoice("PINV-1")["job"] is None
	assert names(module.my_orders(search="dana")["orders"]) == []
	assert names(module.my_orders(search="T1")["orders"]) == []
	assert names(module.my_invoices("all", search="ann cole")["invoices"]) == []


# A desk user


@pytest.fixture
def desk_user(site):
	"""A desk user with the Supplier role (an Administrator has every role) who is on no Supplier's Portal Users."""
	site.who.user_type = "System User"
	site.who.roles = ["Supplier", "System Manager"]
	site.companies.return_value = []
	site.parents[:] = []

	return site


def test_a_desk_user_reads_the_submitted_orders_and_invoices_of_every_supplier_that_their_rights_allow(
	desk_user,
):
	"""The ERP's own list reads a desk user's documents by the user's own rights, whatever Supplier they belong to."""
	assert sorted(names(module.my_orders()["orders"])) == ["PO-1", "PO-3"]
	assert names(module.my_orders("billed")["orders"]) == ["PO-2"]
	assert sorted(names(module.my_invoices("not_paid")["invoices"])) == ["PINV-2", "PINV-5"]
	assert module.invoice_totals() == {
		"not_paid": 175 + 60 + 50 + 175,
		"overdue": 50,
		"paid_last_30_days": 145 + 50 + 180,
		"currency": "USD",
	}


def test_a_desk_user_is_not_shown_what_their_rights_hide(desk_user):
	desk_user.hidden.update({"PO-3", "PINV-2", "PINV-5"})

	assert names(module.my_orders()["orders"]) == ["PO-1"]
	assert sorted(names(module.my_invoices("not_paid")["invoices"])) == ["PINV-3", "PINV-6"]
	assert module.invoice_totals()["not_paid"] == 60 + 50


def test_a_desk_user_sees_the_job_of_an_order_only_when_their_rights_let_them_read_the_task(desk_user):
	desk_user.hidden.add("T3")

	rows = {row["name"]: row["job"] for row in module.my_orders()["orders"]}

	assert rows["PO-1"]["customer_name"] == "Dana Ortiz"
	assert rows["PO-3"] is None


def test_a_desk_user_searches_the_orders_by_the_job_of_any_supplier_that_they_may_read(desk_user):
	assert names(module.my_orders(search="ray")["orders"]) == ["PO-3"]
	assert names(module.my_orders(search="T3")["orders"]) == ["PO-3"]

	desk_user.hidden.add("T3")

	assert names(module.my_orders(search="ray")["orders"]) == []
	assert names(module.my_orders(search="T3")["orders"]) == []


def test_a_desk_user_finds_the_order_of_a_job_past_the_first_thousand_jobs_their_search_finds(desk_user):
	"""Ray Kim has 1,001 jobs. Only the last one's order is billed, so the billed tab lists it alone."""
	tasks, offers, orders = (
		desk_user.tables["Task"],
		desk_user.tables["Assignment Offer"],
		desk_user.tables["Purchase Order"],
	)
	for number in range(1, 1002):
		tasks.append(Row(name=f"T-RAY-{number}", customer="CUST-3", contractor="Bolt Service"))
		offers.append(
			Row(
				reference_doctype="Task",
				reference_name=f"T-RAY-{number}",
				party_type="Supplier",
				party="Bolt Service",
				status="Accepted",
				purchase_order=f"PO-RAY-{number}",
				creation=f"{number:05}",
			)
		)
		orders.append(
			order(f"PO-RAY-{number}", supplier="Bolt Service", per_billed=100 if number == 1001 else 0)
		)

	assert names(module.my_orders("billed", search="ray")["orders"]) == ["PO-RAY-1001"]


def test_a_desk_user_on_no_suppliers_portal_users_is_refused_one_order_and_one_invoice_like_erpnexts_own_page(
	desk_user,
):
	"""The ERP's page for one document asks the Portal Users rule, which a desk user passes only for their own Suppliers."""
	with pytest.raises(Denied, match="This purchase order is not yours."):
		module.get_order("PO-1")
	with pytest.raises(Denied, match="This invoice is not yours."):
		module.get_invoice("PINV-2")


def test_a_desk_user_reads_the_payments_of_every_invoice_their_rights_allow(desk_user):
	"""PE-1 pays 145 on PINV-1, 50 on PINV-6 and 180 on Bolt's PINV-5, and a desk user may read all three."""
	desk_user.parents[:] = ["Acme Repair"]

	assert module.invoice_totals()["paid_last_30_days"] == 375
	assert [payment["payment"] for payment in module.get_invoice("PINV-1")["payments"]] == ["PE-1"]


def test_a_desk_user_is_not_shown_a_payment_their_rights_hide(desk_user):
	"""The ERP's desk refuses them the Payment Entry, so its date, check no. and amount are not shown."""
	desk_user.parents[:] = ["Acme Repair"]
	desk_user.hidden.add("PE-1")

	row = next(row for row in module.my_invoices("paid")["invoices"] if row["name"] == "PINV-1")

	assert (row["paid_on"], row["check_no"]) == (None, None)
	assert module.get_invoice("PINV-1")["payments"] == []
	assert module.invoice_totals()["paid_last_30_days"] == 0


def test_a_desk_user_with_no_right_on_payment_entry_or_task_gets_the_lists_without_payments_or_jobs(
	desk_user,
):
	"""The ERP's own list works for them (a Purchase User reads invoices but no Payment Entry), so the pages do too."""
	desk_user.parents[:] = ["Acme Repair"]
	desk_user.no_right.update({"Payment Entry", "Task"})

	row = next(row for row in module.my_invoices("paid")["invoices"] if row["name"] == "PINV-1")
	orders = module.my_orders()["orders"]

	assert (row["paid_on"], row["check_no"], row["job"]) == (None, None, None)
	assert sorted((order["name"], order["job"]) for order in orders) == [("PO-1", None), ("PO-3", None)]
	assert names(module.my_orders(search="dana")["orders"]) == []
	assert module.invoice_totals()["paid_last_30_days"] == 0
	assert module.get_invoice("PINV-1")["payments"] == []


def test_a_user_of_a_custom_user_type_reads_by_their_own_rights_as_erpnexts_own_list_does(desk_user):
	"""The ERP reads by Portal Users only for a Website User; any other user type reads by its rights."""
	desk_user.who.user_type = "Field Office"

	assert sorted(names(module.my_orders()["orders"])) == ["PO-1", "PO-3"]


def test_a_desk_user_who_is_on_a_suppliers_portal_users_reads_that_suppliers_order_page(desk_user):
	desk_user.parents[:] = ["Acme Repair"]

	assert module.get_order("PO-1")["name"] == "PO-1"
	assert module.get_invoice("PINV-2")["name"] == "PINV-2"

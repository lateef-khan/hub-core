# License: MIT
"""The offer calls of a contractor user. The rights are the point: each call is tried as a contractor with their own offer,
with another company's offer, and as a person who has no contractor (a Customer, a person taken out of the Portal Users, a
person whose Supplier was disabled), on a small fake database that holds the Portal Users and the Suppliers."""

from datetime import datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import contractor_user
from hub_erp.service.contractors import offer_portal as module

NOW = datetime(2026, 11, 3, 9, 0)


class Denied(Exception):
	pass


class Invalid(Exception):
	pass


class Refused(Exception):
	pass


class Row(dict):
	__getattr__ = dict.get


def throw(message, exc=Refused):
	raise exc(message)


def kept(row, filters):
	for field, wanted in filters.items():
		have = row.get(field)
		if isinstance(wanted, tuple):
			operator, operand = wanted
			if operator == "in" and have not in operand:
				return False
			if operator == ">" and not have > operand:
				return False
		elif have != wanted:
			return False
	return True


def offer(name, contractor, task, status="Offered", reply_by=datetime(2026, 11, 5, 9, 0), **values):
	return Row(
		name=name,
		party_type="Supplier",
		party=contractor,
		reference_doctype="Task",
		reference_name=task,
		status=status,
		reply_by=reply_by,
		link_expires=int(reply_by.timestamp()),
		creation=NOW,
		**values,
	)


@pytest.fixture
def site():
	"""Sam is on the Portal Users of Acme Repair. Acme has OFFER-1 for T1 (open until Nov 5), OFFER-2 for T2 (open until
	Nov 4), OFFER-3 (already Accepted) and OFFER-4 (open, but its time passed). Bolt Service, another company, has OFFER-5.
	Old Co is a disabled contractor with OFFER-6. Jane is a Customer and Gus was taken out of the Portal Users."""
	tables = {
		"Portal User": [
			Row(user="sam@acme.example", parenttype="Supplier", parent="Acme Repair"),
			Row(user="gus@acme.example", parenttype="Supplier", parent="Old Co"),
		],
		"Supplier": [
			Row(name="Acme Repair", disabled=0, supplier_group="Contractors", labor_pricing="Per hour"),
			Row(name="Bolt Service", disabled=0, supplier_group="Contractors", labor_pricing="Per hour"),
			Row(name="Old Co", disabled=1, supplier_group="Contractors", labor_pricing="Per hour"),
		],
		"Assignment Offer": [
			offer("OFFER-1", "Acme Repair", "T1", estimate_hours=2.5),
			offer("OFFER-2", "Acme Repair", "T2", reply_by=datetime(2026, 11, 4, 9, 0)),
			offer("OFFER-3", "Acme Repair", "T3", status="Accepted"),
			offer("OFFER-4", "Acme Repair", "T4", reply_by=datetime(2026, 11, 3, 8, 0)),
			offer("OFFER-5", "Bolt Service", "T1"),
			offer("OFFER-6", "Old Co", "T1"),
		],
		"Task": [
			Row(
				name="T1",
				subject="Service visit SER-WRN-1",
				item_code="F85",
				service_address="ADDR-1",
				warranty_claim="WC-1",
				description="Belt slips",
				exp_start_date="2026-11-10",
				exp_end_date=None,
				customer="CUST-1",
			),
			Row(
				name="T2",
				subject="Service visit SER-WRN-2",
				item_code="F85",
				service_address="ADDR-1",
				warranty_claim=None,
				description="Display dead",
				exp_start_date="2026-11-09 09:00:00",
				exp_end_date="2026-11-12 11:00:00",
				customer="CUST-1",
			),
		],
		"Item": [Row(name="F85", item_name="SOLE F85 Treadmill")],
		"Address": [Row(name="ADDR-1", pincode="78704")],
		"Warranty Claim": [Row(name="WC-1", complaint="<p>The belt slips under load.</p>")],
	}

	def get_all(doctype, filters=None, fields=None, pluck=None, order_by=None, as_list=False):
		rows = [row for row in tables[doctype] if kept(row, filters or {})]
		if order_by and order_by.startswith("reply_by"):
			rows = sorted(rows, key=lambda row: row.reply_by)
		if pluck:
			return [row[pluck] for row in rows]
		if as_list:
			return [tuple(row[field] for field in fields) for row in rows]
		return rows

	def get_value(doctype, name, fields, as_dict=False):
		if doctype == "User":
			return "Website User"
		row = next((row for row in tables[doctype] if row.name == name), None)
		return Row({field: row.get(field) for field in fields}) if row and as_dict else None

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(contractor_user, "frappe", frappe),
		mock.patch.object(module.portal, "frappe", frappe),
		mock.patch.object(module.field_jobs, "frappe", frappe),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module.portal, "_", side_effect=lambda text: text),
		mock.patch.object(module.field_jobs, "_", side_effect=lambda text: text),
		mock.patch.object(contractor_user, "_", side_effect=lambda text: text),
		mock.patch.object(contractor_user.settings, "contractor_group", return_value="Contractors"),
		mock.patch.object(contractor_user.explorer, "groups_under", return_value=["Contractors"]),
		mock.patch.object(module, "now_datetime", return_value=NOW),
		mock.patch.object(module, "cint", side_effect=lambda value: int(value or 0)),
		mock.patch.object(module, "flt", side_effect=lambda value: float(value or 0)),
		mock.patch.object(
			module, "fmt_money", side_effect=lambda amount, currency: f"{currency} {amount:.2f}"
		),
		mock.patch.object(
			module, "getdate", side_effect=lambda value: datetime.fromisoformat(str(value)).date()
		),
		mock.patch.object(
			module.portal,
			"strip_html_tags",
			side_effect=lambda text: text.replace("<p>", "").replace("</p>", ""),
		),
		mock.patch.object(module.settings, "estimate_hours", return_value=1.5),
		mock.patch.object(module.explorer, "read_prices", return_value={"Acme Repair": {"rate": object()}}),
		mock.patch.object(module.explorer, "priced") as priced,
		mock.patch.object(module.offers, "answer_checked", return_value="Accepted") as answer_checked,
	):
		frappe.PermissionError = Denied
		frappe.ValidationError = Invalid
		frappe.throw.side_effect = throw
		frappe.session.user = "sam@acme.example"
		frappe.db.get_value.side_effect = get_value
		frappe.get_all.side_effect = get_all
		priced.return_value = {"estimate": 142.5, "currency": "USD", "estimate_basis": "1.5 h × USD 95.00"}
		yield SimpleNamespace(frappe=frappe, tables=tables, priced=priced, answer_checked=answer_checked)


def sign_in(site, user):
	site.frappe.session.user = user


CALLS = {
	"my_offers": lambda: module.my_offers(),
	"answer_offer": lambda: module.answer_offer("OFFER-1", 1),
}


# Who may call


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize(
	"user",
	["jane@customer.example", "gus@acme.example", "nobody@acme.example"],
	ids=["customer", "disabled", "removed"],
)
def test_a_person_with_no_contractor_is_refused_before_any_offer_is_read(site, call, user):
	"""Jane is a Customer; Gus is on the Portal Users of a disabled Supplier; the third was taken out of the Portal Users."""
	sign_in(site, user)

	with pytest.raises(Denied):
		CALLS[call]()

	site.answer_checked.assert_not_called()
	assert "Assignment Offer" not in [call.args[0] for call in site.frappe.get_all.call_args_list]


def test_a_contractor_may_ask_for_the_offers_of_one_of_their_own_companies_only(site):
	with pytest.raises(Denied):
		module.my_offers(company="Bolt Service")


@pytest.mark.parametrize("offer_name", ["OFFER-5", "OFFER-6", "OFFER-404"])
def test_an_offer_of_another_company_and_an_offer_that_is_not_there_get_the_same_refusal(site, offer_name):
	with pytest.raises(Denied, match="This offer is not yours."):
		module.answer_offer(offer_name, 1)

	site.answer_checked.assert_not_called()


# The list


def test_the_list_is_the_open_offers_of_the_callers_company_the_soonest_reply_first(site):
	listed = module.my_offers()

	assert [row["name"] for row in listed] == ["OFFER-2", "OFFER-1"]


def test_an_offer_shows_the_job_before_an_accept_with_no_customer_phone_or_address(site):
	listed = {row["name"]: row for row in module.my_offers()}

	assert listed["OFFER-1"] == {
		"name": "OFFER-1",
		"company": "Acme Repair",
		"task": "T1",
		"subject": "Service visit SER-WRN-1",
		"item_name": "SOLE F85 Treadmill",
		"postal_code": "78704",
		"problem": "The belt slips under load.",
		"exp_start_date": "2026-11-10",
		"exp_end_date": None,
		"visit_by": "2026-11-10",
		"reply_by": datetime(2026, 11, 5, 9, 0),
		"estimate": "USD 142.50",
		"estimate_basis": "1.5 h × USD 95.00",
	}


def test_the_job_is_wanted_by_its_planned_end_else_its_planned_start_else_by_no_day(site):
	listed = {row["name"]: row for row in module.my_offers()}
	site.tables["Task"][0].update(exp_start_date=None)

	assert listed["OFFER-2"]["visit_by"] == "2026-11-12"
	assert {row["name"]: row for row in module.my_offers()}["OFFER-1"]["visit_by"] is None


def test_the_estimate_counts_the_hours_of_the_offer_and_the_default_for_an_offer_with_none(site):
	module.my_offers()

	hours = {call.args[2] for call in site.priced.call_args_list}
	assert hours == {2.5, 1.5}


def test_the_estimate_is_blank_when_the_pricing_gives_none(site):
	site.priced.return_value = {"estimate": None, "currency": "", "estimate_basis": ""}

	listed = module.my_offers()

	assert [(row["estimate"], row["estimate_basis"]) for row in listed] == [(None, ""), (None, "")]


def test_a_person_with_no_open_offer_gets_an_empty_list(site):
	site.tables["Assignment Offer"].clear()

	assert module.my_offers() == []


# The answer


def test_an_accept_goes_through_the_one_answer_path_with_no_note(site):
	assert module.answer_offer("OFFER-1", "1", "Price", "Too low") == "Accepted"

	name, values, accepted, note = site.answer_checked.call_args.args
	assert (name, values.reference_name, accepted, note) == ("OFFER-1", "T1", True, None)


def test_a_decline_keeps_the_reason_then_the_note(site):
	module.answer_offer("OFFER-1", 0, "Price", "Too low for the distance")

	assert site.answer_checked.call_args.args[2:] == (False, "Price: Too low for the distance")


@pytest.mark.parametrize(
	("reason", "note", "kept"),
	[
		("Too far", None, "Too far"),
		(None, "Not this week", "Not this week"),
		(None, None, None),
		("", "  ", None),
	],
)
def test_a_decline_may_have_a_reason_only_a_note_only_or_neither(site, reason, note, kept):
	module.answer_offer("OFFER-1", 0, reason, note)

	assert site.answer_checked.call_args.args[3] == kept


def test_a_reason_that_is_not_one_of_the_five_is_refused(site):
	with pytest.raises(Invalid):
		module.answer_offer("OFFER-1", 0, "Bored")

	site.answer_checked.assert_not_called()

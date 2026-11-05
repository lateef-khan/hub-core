# License: MIT
"""The Purchase Order of an accepted visit: what it holds for each pay type, who makes it, and what happens to it when the
visit leaves the contractor."""

import json
from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import purchase_order as module

TODAY = date(2026, 11, 4)


class Row(dict):
	__getattr__ = dict.get


class Refused(Exception):
	pass


def price(item_code, rate, supplier="", price_list="Acme prices"):
	return {
		"price_list": price_list,
		"item_code": item_code,
		"price_list_rate": rate,
		"currency": "USD",
		"supplier": supplier,
		"valid_from": None,
		"valid_upto": None,
	}


@pytest.fixture
def site():
	"""Acme Repair, paid by `Per hour`, on the Price List "Acme prices", which holds a visit fee of $49 and an hourly
	rate of $95 for every supplier. VISIT-1 is a visit of the company "Sole Co", in the project "PROJ-1", wanted by Nov 10."""
	supplier = SimpleNamespace(
		name="Acme Repair", labor_pricing="Visit fee + per hour", default_price_list="Acme prices"
	)
	prices = [price("Visit fee", 49), price("Labor hour", 95)]
	visit = Row(
		name="VISIT-1",
		company="Sole Co",
		project="PROJ-1",
		exp_start_date="2026-11-08 09:00:00",
		exp_end_date="2026-11-10 11:00:00",
	)

	def get_value(doctype, name, fields, as_dict=False):
		assert (doctype, name) == ("Supplier", "Acme Repair")
		return supplier

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module.explorer, "frappe") as explorer_frappe,
		mock.patch.object(module.explorer, "flt", float),
		mock.patch.object(module.explorer, "fmt_money", lambda amount, currency: f"{amount:.2f}"),
		mock.patch.object(module.explorer, "today", return_value=TODAY),
		mock.patch.object(module.explorer, "getdate", lambda value: value),
		mock.patch.object(module, "today", return_value=TODAY),
		mock.patch.object(module, "getdate", lambda value: datetime.fromisoformat(str(value)).date()),
		mock.patch.object(module.settings, "visit_fee_item", return_value="Visit fee"),
		mock.patch.object(module.settings, "labor_hour_item", return_value="Labor hour"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		explorer_frappe.db.get_value.side_effect = get_value
		explorer_frappe.get_all.side_effect = lambda doctype, **kwargs: [dict(row) for row in prices]
		yield SimpleNamespace(frappe=frappe, supplier=supplier, prices=prices, visit=visit)


def lines(values):
	return [(item["item_code"], item["qty"], item["rate"]) for item in values["items"]]


# What the order holds


def test_a_visit_fee_plus_hours_pay_type_orders_the_fee_once_and_the_estimated_hours(site):
	values = module.order_values("Acme Repair", site.visit, 1.5)

	assert lines(values) == [("Visit fee", 1, 49), ("Labor hour", 1.5, 95)]


def test_a_per_hour_pay_type_orders_the_estimated_hours_only(site):
	site.supplier.labor_pricing = "Per hour"

	assert lines(module.order_values("Acme Repair", site.visit, 2)) == [("Labor hour", 2, 95)]


def test_a_flat_pay_type_orders_the_visit_fee_whatever_the_estimated_hours(site):
	site.supplier.labor_pricing = "Flat per visit"

	assert lines(module.order_values("Acme Repair", site.visit, 4)) == [("Visit fee", 1, 49)]


def test_a_price_made_for_the_contractor_beats_the_base_price(site):
	site.prices.append(price("Labor hour", 80, supplier="Other Co"))
	site.prices.append(price("Labor hour", 105, supplier="Acme Repair"))

	assert lines(module.order_values("Acme Repair", site.visit, 1)) == [
		("Visit fee", 1, 49),
		("Labor hour", 1, 105),
	]


def test_the_order_is_for_the_contractor_on_its_price_list_with_the_visits_company_and_project(site):
	values = module.order_values("Acme Repair", site.visit, 1)

	assert values["doctype"] == "Purchase Order"
	assert (values["supplier"], values["buying_price_list"], values["company"]) == (
		"Acme Repair",
		"Acme prices",
		"Sole Co",
	)
	assert {item["project"] for item in values["items"]} == {"PROJ-1"}
	assert all(item["price_list_rate"] == item["rate"] for item in values["items"])


def test_the_order_is_wanted_by_the_visits_planned_end_and_never_before_today(site):
	assert module.order_values("Acme Repair", site.visit, 1)["schedule_date"] == date(2026, 11, 10)

	site.visit.update(exp_end_date=None, exp_start_date="2026-10-01 09:00:00")
	assert module.order_values("Acme Repair", site.visit, 1)["schedule_date"] == TODAY

	site.visit.update(exp_start_date=None)
	assert module.order_values("Acme Repair", site.visit, 1)["schedule_date"] == TODAY


@pytest.mark.parametrize("missing", ["Visit fee", "Labor hour"])
def test_a_price_the_pay_type_needs_but_the_price_list_lacks_gives_no_order(site, missing):
	site.prices[:] = [row for row in site.prices if row["item_code"] != missing]

	assert module.order_values("Acme Repair", site.visit, 1) is None


def test_a_contractor_with_no_pay_type_gives_no_order(site):
	site.supplier.labor_pricing = None

	assert module.order_values("Acme Repair", site.visit, 1) is None


# Who makes it


def test_the_order_is_made_and_submitted_as_administrator_and_the_user_is_back_after():
	made = []
	with mock.patch.object(module, "frappe") as frappe:
		frappe.session.user = "sam@acme.example"
		order = mock.Mock()
		order.name = "PUR-ORD-1"
		order.insert.side_effect = lambda **_: made.append(("insert", frappe.session.user))
		order.submit.side_effect = lambda: made.append(("submit", frappe.session.user))
		frappe.get_doc.return_value = order

		name = module.place({"doctype": "Purchase Order"})

		assert frappe.session.user == "sam@acme.example"

	assert name == "PUR-ORD-1"
	assert made == [("insert", "Administrator"), ("submit", "Administrator")]


def test_the_user_is_back_when_the_order_is_refused():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.session.user = "sam@acme.example"
		frappe.get_doc.return_value.insert.side_effect = ValueError("Item is disabled")

		with pytest.raises(ValueError, match="Item is disabled"):
			module.place({"doctype": "Purchase Order"})

		assert frappe.session.user == "sam@acme.example"


# When the visit leaves the contractor


@pytest.mark.parametrize(
	("docstatus", "billed", "action"),
	[
		(1, False, module.CANCEL),
		(1, True, module.KEEP),
		(2, False, module.NOTHING),
		(2, True, module.NOTHING),
		(0, False, module.NOTHING),
	],
)
def test_an_order_nothing_is_billed_on_is_cancelled_and_a_billed_one_is_kept(docstatus, billed, action):
	assert module.release_action(docstatus, billed) == action


@pytest.fixture
def released():
	"""VISIT-1's Accepted offers: OFFER-1 of Acme Repair with PUR-ORD-1 (submitted), OFFER-2 of Bolt Service with PUR-ORD-2
	(submitted, billed), OFFER-3 of Old Co with PUR-ORD-3 (already cancelled) and OFFER-4 of Acme, a booking, with no order."""
	orders = {"PUR-ORD-1": 1, "PUR-ORD-2": 1, "PUR-ORD-3": 2}
	offers = [
		Row(name="OFFER-1", contractor="Acme Repair", purchase_order="PUR-ORD-1"),
		Row(name="OFFER-2", contractor="Bolt Service", purchase_order="PUR-ORD-2"),
		Row(name="OFFER-3", contractor="Old Co", purchase_order="PUR-ORD-3"),
	]
	billed = {"PUR-ORD-2"}
	refused = {}
	cancelled, comments = [], []

	def cancel(name):
		if name in refused:
			frappe.local.message_log.append(refused[name])
			raise Refused(refused[name])
		cancelled.append(name)

	def get_doc(doctype, name):
		doc = mock.Mock()
		doc.name = name
		doc.cancel.side_effect = lambda: cancel(name)
		doc.add_comment.side_effect = lambda kind, text: comments.append(text)
		return doc

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.session.user = "rep@example.com"
		frappe.local.message_log = ["The visit was saved."]
		frappe.get_all.return_value = offers
		frappe.db.get_value.side_effect = lambda doctype, name, field: orders[name]
		frappe.db.exists.side_effect = lambda doctype, filters: filters["purchase_order"] in billed
		frappe.get_doc.side_effect = get_doc
		yield SimpleNamespace(frappe=frappe, refused=refused, cancelled=cancelled, comments=comments)


def test_a_visit_given_to_another_contractor_cancels_the_unbilled_order_of_the_one_who_lost_it(released):
	module.release("VISIT-1", "Bolt Service", "The visit was given to Bolt Service.")

	assert released.cancelled == ["PUR-ORD-1"]
	assert released.comments == [
		"Purchase Order PUR-ORD-1 was cancelled. The visit was given to Bolt Service. Nothing was billed on it."
	]


def test_a_billed_order_of_the_one_who_lost_the_visit_is_kept_and_the_visit_says_so(released):
	module.release("VISIT-1", "Acme Repair", "The visit was given to Acme Repair.")

	assert released.cancelled == []
	assert released.comments == [
		"Purchase Order PUR-ORD-2 was kept because it is billed. The visit was given to Acme Repair."
	]


def test_a_cancelled_visit_cancels_every_unbilled_order_and_keeps_the_billed_ones(released):
	module.release("VISIT-1", None, "The visit is Cancelled.")

	assert released.cancelled == ["PUR-ORD-1"]
	assert released.comments == [
		"Purchase Order PUR-ORD-1 was cancelled. The visit is Cancelled. Nothing was billed on it.",
		"Purchase Order PUR-ORD-2 was kept because it is billed. The visit is Cancelled.",
	]


def test_an_order_erpnext_will_not_cancel_is_kept_and_the_visit_is_still_saved(released):
	"""ERPNext refuses to cancel a Closed order (`check_on_hold_or_closed_status`)."""
	released.refused["PUR-ORD-1"] = "Purchase Order PUR-ORD-1 is Closed"

	module.release("VISIT-1", "Bolt Service", "The visit was given to Bolt Service.")

	assert released.cancelled == []
	assert released.comments == [
		(
			"Purchase Order PUR-ORD-1 was kept because ERPNext could not cancel it: Purchase Order PUR-ORD-1 is Closed "
			"The visit was given to Bolt Service."
		)
	]
	released.frappe.db.rollback.assert_called_once_with(save_point=module.SAVEPOINT)
	assert released.frappe.local.message_log == ["The visit was saved."]


# The real hours

POI_FEE = Row(
	name="POI-1",
	item_code="Visit fee",
	qty=1,
	rate=49,
	uom="Nos",
	conversion_factor=1,
	schedule_date=date(2026, 11, 10),
	description="Visit fee",
)
POI_HOURS = Row(
	name="POI-2",
	item_code="Labor hour",
	qty=1.5,
	rate=95,
	uom="Hour",
	conversion_factor=1,
	schedule_date=date(2026, 11, 10),
	description="Labor hour",
)


def changed(site, order, hours=2.25):
	"""Changes the hours of PO-1, which is `order`. Returns whether it did, who ERPNext's Update Items ran as, and the rows it was
	given."""
	site.frappe.get_doc.return_value = order
	site.frappe.session.user = "mia@hub.example"
	ran_as = []
	with mock.patch.object(
		module, "update_child_qty_rate", side_effect=lambda *args: ran_as.append(site.frappe.session.user)
	) as update:
		result = module.change_labor_hours("PO-1", hours)

	return result, ran_as, update


def test_the_real_hours_change_the_labor_hour_quantity_through_update_items_and_send_every_other_row_unchanged(
	site,
):
	result, _ran_as, update = changed(site, SimpleNamespace(docstatus=1, items=[POI_FEE, POI_HOURS]))

	assert result is True
	parent, rows, order = update.call_args.args
	assert (parent, order) == ("Purchase Order", "PO-1")
	assert json.loads(rows) == [
		{
			"docname": "POI-1",
			"item_code": "Visit fee",
			"qty": 1,
			"rate": 49,
			"uom": "Nos",
			"conversion_factor": 1,
			"schedule_date": "2026-11-10",
			"description": "Visit fee",
		},
		{
			"docname": "POI-2",
			"item_code": "Labor hour",
			"qty": 2.25,
			"rate": 95,
			"uom": "Hour",
			"conversion_factor": 1,
			"schedule_date": "2026-11-10",
			"description": "Labor hour",
		},
	]


def test_the_hours_are_changed_as_administrator_and_the_person_is_back_afterwards(site):
	_result, ran_as, _update = changed(site, SimpleNamespace(docstatus=1, items=[POI_HOURS]))

	assert ran_as == ["Administrator"]
	assert site.frappe.session.user == "mia@hub.example"


@pytest.mark.parametrize(
	"order",
	[
		SimpleNamespace(docstatus=2, items=[POI_FEE, POI_HOURS]),
		SimpleNamespace(docstatus=1, items=[POI_FEE]),
	],
	ids=["cancelled", "no labor hour line"],
)
def test_an_order_that_is_not_submitted_or_has_no_labor_hour_line_is_left_alone(site, order):
	result, _ran_as, update = changed(site, order)

	assert result is False
	update.assert_not_called()

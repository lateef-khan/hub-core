# License: MIT
"""The page a contractor opens from an offer email's Accept link."""

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import offer_flow
from hub_erp.service.contractors import offer_pages as module

TODAY = date(2026, 11, 4)


class Row(dict):
	__getattr__ = dict.get


def price(item_code, rate):
	return {
		"price_list": "Acme prices",
		"item_code": item_code,
		"price_list_rate": rate,
		"currency": "USD",
		"supplier": "",
		"valid_from": None,
		"valid_upto": None,
	}


@pytest.fixture
def page():
	"""OFFER-1 of TASK-1 to Acme Repair, paid by `Visit fee + per hour`, with a visit fee of $49 and $95 an hour on its
	Price List. The office estimated the job at 1.5 hours."""
	offer = Row(
		name="OFFER-1",
		contractor="Acme Repair",
		reference_name="TASK-1",
		reply_by="2026-11-05 09:00:00",
		estimate_hours=1.5,
	)
	supplier = Row(name="Acme Repair", labor_pricing="Visit fee + per hour", default_price_list="Acme prices")
	prices = [price("Visit fee", 49), price("Labor hour", 95)]

	def get_value(doctype, name, fields, as_dict=False):
		if doctype == "Contractor Offer":
			return offer
		if doctype == "Task":
			return ("Treadmill belt slips", None, None)
		raise AssertionError(doctype)

	shown = []
	portal, explorer, pricing = (
		module.offer_portal,
		module.offer_portal.explorer,
		module.offer_portal.explorer.pricing,
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "format_datetime", side_effect=str),
		mock.patch.object(module.offer_link, "state", return_value=offer_flow.LINK_OK),
		mock.patch.object(portal, "frappe") as portal_frappe,
		mock.patch.object(portal, "flt", lambda value: float(value or 0)),
		mock.patch.object(portal, "fmt_money", lambda amount, currency: f"${amount:.2f}"),
		mock.patch.object(portal.settings, "estimate_hours", return_value=1.0),
		mock.patch.object(portal.settings, "visit_fee_item", return_value="Visit fee"),
		mock.patch.object(portal.settings, "labor_hour_item", return_value="Labor hour"),
		mock.patch.object(explorer, "frappe") as explorer_frappe,
		mock.patch.object(explorer, "flt", float),
		mock.patch.object(explorer, "fmt_money", lambda amount, currency: f"${amount:.2f}"),
		mock.patch.object(explorer, "today", return_value=TODAY),
		mock.patch.object(explorer, "getdate", lambda value: value),
		mock.patch.object(pricing, "_", side_effect=lambda text: text),
	):
		frappe.db.get_value.side_effect = get_value
		frappe.form_dict = {module.offer_link.SIGNATURE: "sig"}
		frappe.session.data = {}
		frappe.respond_as_web_page.side_effect = lambda title, html, **kwargs: shown.append(html)
		portal_frappe.get_all.return_value = [supplier]
		explorer_frappe.get_all.side_effect = lambda doctype, **kwargs: [dict(row) for row in prices]
		yield SimpleNamespace(offer=offer, shown=shown)


# The worked example of the design (section 14.6): a visit fee of $49 and $95 an hour, a 1.5 hour visit, is $191.50.
def test_the_accept_page_shows_the_pay_for_the_hours_the_office_estimated_and_how_it_adds_up(page):
	module.open_offer("OFFER-1", "accept", "1730000000")

	assert (
		"<tr><th>Pay Estimate</th><td>$191.50 (Visit fee $49.00 + 1.5 h × $95.00)</td></tr>" in page.shown[0]
	)

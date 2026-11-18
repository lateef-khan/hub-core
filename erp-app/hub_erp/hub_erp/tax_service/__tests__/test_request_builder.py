# License: MIT
"""A document becomes the request a tax service is asked: its ship-to and ship-from, its lines with their tax
codes, and the shipping charge as a line of its own."""

import json
from pathlib import Path
from unittest import mock

import pytest

from hub_erp.state_list import load, lookup
from hub_erp.tax_service import request_builder as module
from hub_erp.tax_service.__tests__.support import Doc, Row
from hub_erp.tax_service.types.tax_address import TaxAddress
from hub_erp.tax_service.types.tax_line import TaxLine
from hub_erp.tax_service.types.tax_service_error import TaxServiceError

ADDRESSES = {
	"ADDR-SHIP": {
		"address_line1": "500 Main St",
		"address_line2": "Unit 4",
		"city": "Seattle",
		"state": "Washington",
		"pincode": "98101",
		"country": "United States",
	},
	"ADDR-WH": {
		"address_line1": "1 Warehouse Rd",
		"address_line2": None,
		"city": "Reno",
		"state": "NV",
		"pincode": "89501",
		"country": "United States",
	},
	"ADDR-NO-ZIP": {
		"address_line1": "Somewhere",
		"address_line2": None,
		"city": None,
		"state": None,
		"pincode": None,
		"country": "United States",
	},
}
# The ISO 3166-2 rows Hub Core ships: `US-TX` Texas, `CA-ON` Ontario, `DE-BY` Bayern.
ISO_ROWS = [tuple(row) for row in json.loads(Path(load.DATA).read_text(encoding="utf-8"))["subdivisions"]]
STORED = {
	("Address", "ADDR-SHIP"): ADDRESSES["ADDR-SHIP"],
	("Address", "ADDR-WH"): ADDRESSES["ADDR-WH"],
	("Address", "ADDR-NO-ZIP"): ADDRESSES["ADDR-NO-ZIP"],
	("Country", "United States"): "us",
	("Shipping Rule", "Ground"): "Freight Income",
	("Sales Invoice", "ACC-SINV-1"): "2026-11-07",
}


@pytest.fixture
def site():
	with mock.patch.object(module, "frappe") as frappe, mock.patch.object(lookup, "frappe") as lookup_frappe:
		frappe.db.get_value.side_effect = lambda doctype, name, *_args, **_kw: STORED.get((doctype, name))
		lookup_frappe.db.get_value.side_effect = lambda doctype, name, *_args, **_kw: STORED.get(
			(doctype, name)
		)
		lookup_frappe.get_all.side_effect = lambda doctype, filters, fields, as_list: [
			row for row in ISO_ROWS if row[0].startswith(filters["common_code"][1].rstrip("%"))
		]
		yield frappe


def codes(item_code):
	return {"TM-100": "P0000000"}.get(item_code)


def order(**fields):
	doc = Doc(
		"Sales Order",
		**{
			"name": "SAL-ORD-1",
			"customer": "CUST-1",
			"transaction_date": "2026-11-07",
			"currency": "USD",
			"company": "Acme",
			"shipping_address_name": "ADDR-SHIP",
			"company_address": "ADDR-WH",
			"shipping_rule": None,
			**fields,
		},
	)
	doc.items = [
		Row(item_code="TM-100", item_name="Treadmill", qty=2, net_amount=1999.98),
		Row(item_code="BELT-1", item_name="Belt", qty=1, net_amount=20.0),
	]
	return doc


def test_the_request_has_the_ship_to_the_ship_from_and_a_line_per_item_with_its_tax_code(site):
	request = module.build_request(order(), codes, shipping_code="FR020100")

	assert request.document_code == "SAL-ORD-1"
	assert request.customer_code == "CUST-1"
	assert request.date == "2026-11-07"
	assert request.currency == "USD"
	assert request.ship_to == TaxAddress("500 Main St", "Unit 4", "Seattle", "WA", "98101", "US")
	assert request.ship_from == TaxAddress("1 Warehouse Rd", "", "Reno", "NV", "89501", "US")
	assert request.lines == (
		TaxLine("1", "TM-100", "Treadmill", 2, 1999.98, "P0000000"),
		TaxLine("2", "BELT-1", "Belt", 1, 20.0, None),
	)


def test_the_shipping_charge_is_a_line_of_its_own_with_the_shipping_tax_code(site):
	doc = order(shipping_rule="Ground")
	doc.taxes = [
		Row(account_head="Freight Income", tax_amount=49.0),
		Row(account_head="Sales Tax", tax_amount=0.0),
	]

	request = module.build_request(doc, codes, shipping_code="FR020100")

	assert request.lines[-1] == TaxLine("shipping", "Shipping", "Shipping", 1, 49.0, "FR020100")


def test_a_shipping_rule_that_charges_nothing_adds_no_line(site):
	doc = order(shipping_rule="Ground")
	doc.taxes = [Row(account_head="Freight Income", tax_amount=0.0)]

	assert len(module.build_request(doc, codes, shipping_code="FR020100").lines) == 2


def test_the_ship_from_is_the_companys_address_when_the_document_names_none(site):
	doc = order()
	doc.company_address = None

	with mock.patch.object(module, "get_company_address", return_value=mock.Mock(company_address="ADDR-WH")):
		request = module.build_request(doc, codes, shipping_code=None)

	assert request.ship_from.city == "Reno"


def test_the_ship_to_falls_back_to_the_billing_address(site):
	doc = order()
	doc.shipping_address_name = None
	doc.customer_address = "ADDR-SHIP"

	assert module.build_request(doc, codes, shipping_code=None).ship_to.city == "Seattle"


def test_a_quotation_names_its_customer_by_party_name(site):
	doc = order()
	doc.customer = None
	doc.party_name = "CUST-9"

	assert module.build_request(doc, codes, shipping_code=None).customer_code == "CUST-9"


def test_a_document_with_no_ship_to_cannot_be_priced(site):
	doc = order()
	doc.shipping_address_name = None

	with pytest.raises(TaxServiceError, match="shipping address"):
		module.build_request(doc, codes, shipping_code=None)


def test_a_ship_to_with_no_zip_code_and_no_city_and_state_cannot_be_priced(site):
	doc = order()
	doc.shipping_address_name = "ADDR-NO-ZIP"

	with pytest.raises(TaxServiceError, match="ZIP"):
		module.build_request(doc, codes, shipping_code=None)


def test_a_return_names_the_invoice_it_gives_back_and_its_date(site):
	doc = order(is_return=1, return_against="ACC-SINV-1")
	doc.items = [Row(item_code="TM-100", item_name="Treadmill", qty=-1, net_amount=-999.99)]

	request = module.build_request(doc, codes, shipping_code=None)

	assert (request.original_code, request.original_date) == ("ACC-SINV-1", "2026-11-07")
	assert (request.lines[0].quantity, request.lines[0].amount) == (1, -999.99)


@pytest.mark.parametrize(
	("typed", "country", "code"),
	[
		("Washington", "US", "WA"),
		("wa", "US", "WA"),
		("US-TX", "US", "TX"),
		("District of Columbia", "US", "DC"),
		("Ontario", "CA", "ON"),
		("Ontario", "US", "Ontario"),
		("", "US", ""),
		("Ontario", "", "Ontario"),
	],
)
def test_a_state_goes_to_the_service_as_its_iso_3166_2_code(site, typed, country, code):
	assert module.region_code(typed, country) == code

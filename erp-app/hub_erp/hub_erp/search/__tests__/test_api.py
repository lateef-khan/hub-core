# License: MIT

from unittest import mock

import pytest

from hub_erp.search import api, engine
from hub_erp.search.__tests__.fake_site import FakeSite, Meta


@pytest.fixture
def site():
	site = FakeSite()
	site.metas["Customer"] = Meta({"customer_name": "Data"}, title_field="customer_name")
	with (
		site.serving(engine, api),
		mock.patch.object(api, "cstr", side_effect=lambda value: "" if value is None else str(value)),
		mock.patch.object(api, "cint", side_effect=lambda value: int(value or 0)),
	):
		yield site


def test_a_customer_is_found_with_its_name(site):
	site.add("Customer", "CUST-0001", customer_name="Jane Alvarez")

	assert api.find("Customer", "jane") == [{"name": "CUST-0001", "customer_name": "Jane Alvarez"}]


def test_text_shorter_than_the_rules_fewest_characters_finds_nothing(site):
	site.add("Customer", "J1", customer_name="Jane Alvarez")

	assert api.find("Customer", "J") == []
	assert site.reads == []


def test_the_rows_asked_for_are_capped(site):
	for n in range(api.PAGE_MAX + 5):
		site.add("Customer", f"CUST-{n:04}", customer_name=f"Customer {n}")

	assert len(api.find("Customer", "CUST", page_len=api.PAGE_MAX + 5)) == api.PAGE_MAX


def test_a_doctype_with_no_rule_is_refused(site):
	with pytest.raises(PermissionError):
		api.find("Bike", "1150")

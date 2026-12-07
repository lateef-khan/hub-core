# License: MIT
"""How the Tracking Services table is read (docs/erp-app/tracking/providers.md)."""

from unittest import mock

import pytest

from hub_erp.shipping.tracking import settings


class Row(dict):
	__getattr__ = dict.get

	def get_password(self, fieldname, raise_exception=True):
		return self[fieldname]


@pytest.fixture
def table():
	rows = []
	doc = mock.Mock()
	doc.get.side_effect = lambda fieldname: rows if fieldname == settings.SERVICES_TABLE else None
	with mock.patch.object(settings, "frappe") as frappe:
		frappe.get_cached_doc.side_effect = lambda doctype: doc if doctype == settings.SETTINGS else None
		yield rows


def test_the_providers_come_in_the_order_of_the_rows(table):
	table += [Row(service="Two", api_key="b"), Row(service="", api_key="d"), Row(service="One", api_key="a")]

	assert settings.service_names() == ["Two", "One"]


def test_a_provider_gets_the_key_of_its_own_row(table):
	table += [Row(service="One", api_key="a"), Row(service="Two", api_key="b")]

	assert settings.key_of("Two") == "b"


@pytest.mark.parametrize("rows", [[], [Row(service="Two", api_key="a")], [Row(service="One", api_key=None)]])
def test_a_provider_with_no_row_or_no_key_has_a_blank_key(table, rows):
	table += rows

	assert settings.key_of("One") == ""


def test_a_provider_gets_the_secret_key_of_its_own_row(table):
	table += [
		Row(service="One", api_key="a", secret_key="s1"),
		Row(service="Two", api_key="b", secret_key="s2"),
	]

	assert settings.secret_of("Two") == "s2"


@pytest.mark.parametrize(
	("environment", "expected"), [("Sandbox", True), ("Production", False), (None, False)]
)
def test_only_a_row_set_to_sandbox_asks_the_test_server(table, environment, expected):
	table += [Row(service="One", api_key="a", environment=environment)]

	assert settings.is_sandbox("One") is expected

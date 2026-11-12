# License: MIT
"""The seam of the check when Geolocation Settings is saved (`settings_check.validate`, its `validate` hook). The services
that need a key are the ones the Address Service table's own help text names: "Geoapify, LocationIQ and HERE need one."
"""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.geolocation import registry, settings_check
from hub_erp.geolocation.providers import geoapify, here, locationiq, nominatim

SERVICES = {
	"Geoapify": geoapify.Geoapify,
	"LocationIQ": locationiq.LocationIQ,
	"HERE": here.Here,
	"Nominatim": nominatim.Nominatim,
}


class Refused(Exception):
	pass


def row(idx, service, api_key=""):
	values = {"idx": idx, "service": service, "api_key": api_key}
	return SimpleNamespace(**values, get=lambda field, default=None: values.get(field, default))


def settings_doc(*rows):
	return SimpleNamespace(
		get=lambda field, default=None: list(rows) if field == "address_services" else default
	)


@pytest.fixture(autouse=True)
def frappe():
	frappe = mock.MagicMock()
	frappe.get_hooks.return_value = {name: [name] for name in SERVICES}
	frappe.get_attr.side_effect = lambda path: SERVICES[path]

	def throw(message, title=None):
		raise Refused(message)

	frappe.throw.side_effect = throw
	with mock.patch.object(registry, "frappe", frappe), mock.patch.object(settings_check, "frappe", frappe):
		yield frappe


@pytest.mark.parametrize("service", ["Geoapify", "LocationIQ", "HERE"])
def test_a_row_whose_service_needs_a_key_and_has_none_is_refused(service):
	doc = settings_doc(row(1, "Nominatim"), row(2, service))

	with pytest.raises(Refused) as refused:
		settings_check.validate(doc)

	assert str(refused.value) == f"Row 2: {service} needs an API key. Add its key, or delete the row."


def test_rows_with_their_keys_and_a_nominatim_row_with_none_are_saved():
	doc = settings_doc(
		row(1, "Geoapify", "*" * 32),
		row(2, "LocationIQ", "pk.new-key"),
		row(3, "HERE", "key"),
		row(4, "Nominatim"),
	)

	settings_check.validate(doc)

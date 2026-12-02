# License: MIT
"""The seams of the tile setting: the two boots a page reads it from (`extend_boot` on Desk, `update_website_context` on the
website) and the save of Geolocation Settings (`clear_boot`).

Geoapify's free plan asks for "Powered by Geoapify" on a map that shows its results (its terms of use), and LocationIQ's for
"Search by LocationIQ.com" (https://locationiq.com/pricing); the framework keeps the Desk boot of each user in the cache hash
"bootinfo" (frappe/sessions.py)."""

from unittest import mock

import pytest

from hub_erp.geolocation import registry
from hub_erp.geolocation import settings as geolocation_settings
from hub_erp.geolocation.providers.geoapify import Geoapify
from hub_erp.geolocation.providers.locationiq import LocationIQ
from hub_erp.maps import tiles

TILE_URL = "https://tiles.example.org/{z}/{x}/{y}.png"


class Doc(dict):
	"""A framework record as the module reads it: `doc.field` and `doc.get("field")`."""

	__getattr__ = dict.get


SERVICES = {"Geoapify": Geoapify, "LocationIQ": LocationIQ}


@pytest.fixture
def settings():
	values = Doc()
	frappe = mock.MagicMock()
	frappe.get_cached_doc.side_effect = lambda doctype: values if doctype == "Geolocation Settings" else None
	frappe.get_hooks.side_effect = lambda hook: {name: [name] for name in SERVICES}
	frappe.get_attr.side_effect = lambda path: SERVICES[path]
	with (
		mock.patch.object(tiles, "frappe", frappe),
		mock.patch.object(registry, "frappe", frappe),
		mock.patch.object(geolocation_settings, "frappe", frappe),
	):
		yield values, frappe


def services(*names, hidden=()):
	return [Doc(service=name, show_credit=0 if name in hidden else 1) for name in names]


def desk_boot():
	bootinfo = {}
	tiles.extend_boot(bootinfo)
	return bootinfo


def website_boot():
	context = Doc(boot={"lang": "en"})
	tiles.update_website_context(context)
	return context.boot


@pytest.mark.parametrize("boot", [desk_boot, website_boot])
def test_a_page_gets_the_tile_setting_and_the_credit_line_of_the_address_service(settings, boot):
	values, _frappe = settings
	values.update(
		tile_url=f" {TILE_URL} ", tile_attribution="© Example Tiles", address_services=services("Geoapify")
	)

	assert boot()["hub_map_tiles"] == {
		"url": TILE_URL,
		"attribution": "© Example Tiles",
		"geocoder_attribution": "Powered by Geoapify",
	}


def test_a_site_with_no_tile_setting_and_no_address_service_keeps_frappes_own_tiles(settings):
	assert website_boot()["hub_map_tiles"] == {"url": "", "attribution": "", "geocoder_attribution": ""}


def test_every_address_service_in_the_list_is_credited_since_any_of_them_may_have_placed_a_point(settings):
	values, _frappe = settings
	values.update(address_services=services("Geoapify", "LocationIQ"))

	assert (
		desk_boot()["hub_map_tiles"]["geocoder_attribution"]
		== "Powered by Geoapify · Search by LocationIQ.com"
	)


def test_a_service_whose_credit_switch_is_off_is_not_named(settings):
	values, _frappe = settings
	values.update(address_services=services("Geoapify", "LocationIQ", hidden=("Geoapify",)))

	assert desk_boot()["hub_map_tiles"]["geocoder_attribution"] == "Search by LocationIQ.com"


def test_a_save_of_geolocation_settings_drops_every_users_cached_desk_boot(settings):
	_values, frappe = settings

	tiles.clear_boot(Doc(), "on_update")

	frappe.cache.delete_key.assert_called_once_with("bootinfo")

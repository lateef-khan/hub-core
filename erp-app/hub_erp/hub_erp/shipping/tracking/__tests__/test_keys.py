# License: MIT
"""The providers' keys: `ERPNEXT_TRACKING_*` in secrets/<env>.env, written by site setup into the site's config
(docs/erp-app/tracking/providers.md, "Keys")."""

from unittest import mock

import pytest

from hub_erp.shipping.tracking import keys


@pytest.fixture
def site():
	with (
		mock.patch.object(keys, "frappe") as frappe,
		mock.patch.object(keys, "update_site_config") as write,
	):
		frappe.conf = {}
		frappe.write = write
		yield frappe


def test_the_easypost_key_is_read_from_its_setting_and_a_blank_one_is_blank():
	assert keys.load_tracking_keys({"TRACKING_EASYPOST_API_KEY": " EZAK123 "}) == {"EasyPost": "EZAK123"}
	assert keys.load_tracking_keys({}) == {"EasyPost": ""}


def test_a_new_key_is_written_and_a_company_providers_key_is_kept(site):
	site.conf = {keys.CONFIG_KEY: {"Acme": "acme-key"}}

	assert keys.apply_tracking_keys({"EasyPost": "EZAK123"}) == ["EasyPost"]
	site.write.assert_called_once_with(keys.CONFIG_KEY, {"Acme": "acme-key", "EasyPost": "EZAK123"})


def test_a_blank_key_takes_the_provider_out_so_it_is_off(site):
	site.conf = {keys.CONFIG_KEY: {"EasyPost": "EZAK123"}}

	assert keys.apply_tracking_keys({"EasyPost": ""}) == ["EasyPost"]
	site.write.assert_called_once_with(keys.CONFIG_KEY, {})


def test_a_key_the_site_has_already_is_not_written_again(site):
	site.conf = {keys.CONFIG_KEY: {"EasyPost": "EZAK123"}}

	assert keys.apply_tracking_keys({"EasyPost": "EZAK123"}) == []
	assert keys.apply_tracking_keys({"EasyPost": ""}) == ["EasyPost"]
	site.conf = {}
	site.write.reset_mock()
	assert keys.apply_tracking_keys({"EasyPost": ""}) == []
	site.write.assert_not_called()

# License: MIT
"""The seam is `state_fields`: what the framework's `get_hooks` gathers from the `hub_erp_state_fields` key of every installed app,
in install order (the framework makes each field of a dict hook a list of every app's values for it), in; one country for each
state box, out. The rule is the repo's other company hooks' (docs/erp-app/company-hooks.md): the last installed app wins."""

from unittest import mock

import pytest

from hub_erp.state_list import fields as module


@pytest.fixture
def get_hooks():
	with mock.patch.object(module, "frappe") as frappe:
		yield frappe.get_hooks


def test_a_later_app_moves_a_box_to_its_own_country_field_and_adds_its_own_box(get_hooks):
	# hub_erp lists Address and Tax Rule; a company app, installed after it, gives Address another country field and adds a DocType.
	get_hooks.return_value = {
		"Address": {"state": ["country", "custom_country"]},
		"Tax Rule": {"billing_state": ["billing_country"], "shipping_state": ["shipping_country"]},
		"Delivery Stop": {"state": ["country"]},
	}

	assert module.state_fields() == {
		"Address": {"state": "custom_country"},
		"Tax Rule": {"billing_state": "billing_country", "shipping_state": "shipping_country"},
		"Delivery Stop": {"state": "country"},
	}


def test_a_blank_country_from_a_later_app_takes_the_box_out(get_hooks):
	get_hooks.return_value = {
		"Warehouse": {"state": ["System Settings", ""]},
		"Lead": {"state": ["country"]},
	}

	assert module.state_fields() == {"Lead": {"state": "country"}}


def test_no_app_with_the_key_gives_an_empty_list(get_hooks):
	get_hooks.return_value = []

	assert module.state_fields() == {}

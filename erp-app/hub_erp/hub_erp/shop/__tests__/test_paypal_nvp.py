# License: MIT
# TODO(paypal-nvp): tests for the workaround in shop/paypal_nvp.py. Delete with it.

from types import SimpleNamespace
from unittest import mock

from payments.payment_gateways.doctype.paypal_settings import paypal_settings

from hub_erp.shop import paypal_nvp

# A SetExpressCheckout reply as PayPal's NVP endpoint sends it, with its content type.
NVP_BODY = (
	"TOKEN=EC%2d5YK12345AB6789012&TIMESTAMP=2026%2d11%2d06T01%3a02%3a03Z"
	"&CORRELATIONID=a1b2c3d4e5f60&ACK=Success&VERSION=98.0&BUILD=55555555"
)
FORM_ENCODED = "application/x-www-form-urlencoded"
EXPECTED = {
	"TOKEN": ["EC-5YK12345AB6789012"],
	"TIMESTAMP": ["2026-11-06T01:02:03Z"],
	"CORRELATIONID": ["a1b2c3d4e5f60"],
	"ACK": ["Success"],
	"VERSION": ["98.0"],
	"BUILD": ["55555555"],
}


def reply_as(content_type, frappe_returns):
	"""Frappe's `make_post_request` as it answers for a reply of this content type."""
	paypal_nvp.frappe.flags.integration_request = SimpleNamespace(headers={"content-type": content_type})
	return mock.Mock(return_value=frappe_returns)


def test_form_encoded_reply_reads_as_a_dict():
	with mock.patch.object(paypal_settings, "make_post_request", reply_as(FORM_ENCODED, NVP_BODY)):
		paypal_nvp.install()

		assert paypal_settings.make_post_request("https://api-3t.paypal.com/nvp", data=b"x") == EXPECTED


def test_text_plain_reply_is_left_as_frappe_made_it():
	frappe_dict = {"ACK": ["Success"]}

	with mock.patch.object(
		paypal_settings, "make_post_request", reply_as("text/plain; charset=utf-8", frappe_dict)
	):
		paypal_nvp.install()

		assert paypal_settings.make_post_request("https://api-3t.paypal.com/nvp", data=b"x") == frappe_dict


def test_installing_twice_parses_once():
	with mock.patch.object(paypal_settings, "make_post_request", reply_as(FORM_ENCODED, NVP_BODY)):
		paypal_nvp.install()
		paypal_nvp.install()

		assert paypal_settings.make_post_request("https://api-3t.paypal.com/nvp", data=b"x") == EXPECTED

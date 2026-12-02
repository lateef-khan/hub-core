# License: MIT
# TODO(paypal-nvp): tests for the workaround in shop/paypal_nvp.py. Delete with it.

from unittest import mock
from urllib.parse import parse_qs

import pytest
from payments.payment_gateways.doctype.paypal_settings import paypal_settings

from hub_erp.shop import paypal_nvp

# A SetExpressCheckout reply as PayPal's NVP endpoint sends it.
NVP_BODY = (
	"TOKEN=EC%2d5YK12345AB6789012&TIMESTAMP=2026%2d11%2d06T01%3a02%3a03Z"
	"&CORRELATIONID=a1b2c3d4e5f60&ACK=Success&VERSION=98.0&BUILD=55555555"
)
EXPECTED = {
	"TOKEN": ["EC-5YK12345AB6789012"],
	"TIMESTAMP": ["2026-11-06T01:02:03Z"],
	"CORRELATIONID": ["a1b2c3d4e5f60"],
	"ACK": ["Success"],
	"VERSION": ["98.0"],
	"BUILD": ["55555555"],
}


def frappe_reply(content_type):
	"""The framework's `make_post_request` for this body: a dict only for exactly `text/plain; charset=utf-8`."""
	if content_type == "text/plain; charset=utf-8":
		return parse_qs(NVP_BODY)

	return NVP_BODY


@pytest.mark.parametrize(
	"content_type",
	["application/x-www-form-urlencoded", "text/plain;charset=UTF-8", "text/plain; charset=utf-8"],
)
def test_reply_reads_as_a_dict_whatever_its_header(content_type):
	with mock.patch.object(
		paypal_settings, "make_post_request", mock.Mock(return_value=frappe_reply(content_type))
	):
		paypal_nvp.install()

		assert paypal_settings.make_post_request("https://api-3t.paypal.com/nvp", data=b"x") == EXPECTED

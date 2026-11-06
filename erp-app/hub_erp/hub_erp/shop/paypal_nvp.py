# License: MIT
"""PayPal Settings reads PayPal's reply as a dict again.

# TODO(paypal-nvp): This works around frappe/payments issue #256 and PR #259 (both open). Remove it when the
# payments app ships that fix. A search for `TODO(paypal-nvp)` finds every piece: this file, its test, and the
# `override_doctype_class` line in hooks.py.

PayPal's NVP endpoint now answers `application/x-www-form-urlencoded`. Frappe's `make_post_request`
(frappe/integrations/utils.py) makes a dict only for `text/plain; charset=utf-8`, so it hands back the raw
string, and PayPal Settings (payments/payment_gateways/doctype/paypal_settings/paypal_settings.py) fails with
`AttributeError: 'str' object has no attribute 'get'`. Its NVP calls are module-level functions and methods that
all use the module's own `make_post_request` name, so the one place to fix them is that name.

Frappe loads this module when it loads the PayPal Settings class (`override_doctype_class` in hooks.py). Every
PayPal call starts with `frappe.get_doc("PayPal Settings")`, so the fix is in place before the first call.
"""

from urllib.parse import parse_qs

import frappe
from payments.payment_gateways.doctype.paypal_settings import paypal_settings
from payments.payment_gateways.doctype.paypal_settings.paypal_settings import PayPalSettings

FORM_ENCODED = "application/x-www-form-urlencoded"


def install():
	"""Wrap the module's `make_post_request` once."""
	original = paypal_settings.make_post_request
	if getattr(original, "parses_form_encoded", False) is True:
		return

	def make_post_request(*args, **kwargs):
		reply = original(*args, **kwargs)

		# Same parse as Frappe's own for `text/plain`: every value is a list.
		content_type = frappe.flags.integration_request.headers.get("content-type") or ""
		if isinstance(reply, str) and content_type.startswith(FORM_ENCODED):
			return parse_qs(reply)

		return reply

	make_post_request.parses_form_encoded = True
	paypal_settings.make_post_request = make_post_request


install()


class HubPayPalSettings(PayPalSettings):
	"""The payments app's PayPal Settings, unchanged. Frappe needs a class to load this module."""

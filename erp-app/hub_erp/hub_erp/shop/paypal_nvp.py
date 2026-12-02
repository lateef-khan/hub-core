# License: MIT
"""PayPal Settings reads PayPal's reply as a dict again.

# TODO(paypal-nvp): This works around frappe/payments issue #256 and PR #259 (both open). Remove it when the
# payments app ships that fix. A search for `TODO(paypal-nvp)` finds every piece: this file, its test, and the
# `override_doctype_class` line in hooks.py.

PayPal's NVP endpoint now answers `application/x-www-form-urlencoded`. The framework's `make_post_request`
(frappe/integrations/utils.py) makes a dict only for exactly `text/plain; charset=utf-8`, so for any other
header it hands back the raw string, and PayPal Settings
(payments/payment_gateways/doctype/paypal_settings/paypal_settings.py) fails with
`AttributeError: 'str' object has no attribute 'get'`. Its NVP calls are module-level functions and methods that
all use the module's own `make_post_request` name, so the one place to fix them is that name. Every caller of
that name is an NVP call, so a string reply is always an NVP body, whatever its header (as in upstream PR #259).

The framework loads this module when it loads the PayPal Settings class (`override_doctype_class` in hooks.py). Every
PayPal call starts with `frappe.get_doc("PayPal Settings")`, so the fix is in place before the first call.
"""

from urllib.parse import parse_qs

from payments.payment_gateways.doctype.paypal_settings import paypal_settings
from payments.payment_gateways.doctype.paypal_settings.paypal_settings import PayPalSettings


def install():
	"""Wrap the module's `make_post_request`."""
	original = paypal_settings.make_post_request

	def make_post_request(*args, **kwargs):
		reply = original(*args, **kwargs)

		# Same parse as the framework's own for `text/plain`: every value is a list.
		if isinstance(reply, str):
			return parse_qs(reply)

		return reply

	paypal_settings.make_post_request = make_post_request


install()


class HubPayPalSettings(PayPalSettings):
	"""The payments app's PayPal Settings, unchanged. The framework needs a class to load this module."""

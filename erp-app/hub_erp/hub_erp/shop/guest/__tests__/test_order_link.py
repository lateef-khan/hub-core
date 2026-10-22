# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import order_link as module

NOW = 1_000_000


class Denied(Exception):
	pass


@pytest.fixture
def site():
	"""A guest with a link for SO-1, whose Customer CUST-1 belongs to the shopper abc@guest.invalid."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "verify_request", return_value=True) as verify,
		mock.patch.object(
			module,
			"get_signed_params",
			side_effect=lambda params: "&".join(f"{k}={v}" for k, v in params.items()) + "&_signature=SIG",
		) as sign,
		mock.patch.object(module, "get_url", side_effect=lambda path: "https://shop.test" + path),
		mock.patch.object(module, "order_link_days", return_value=60),
		mock.patch.object(module, "time") as clock,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		clock.time.return_value = NOW
		frappe.PermissionError = Denied
		frappe.throw.side_effect = lambda message, exc=Exception: (_ for _ in ()).throw(exc(message))
		frappe.session = SimpleNamespace(user="Guest")
		frappe.local = SimpleNamespace(response={}, login_manager=mock.Mock())
		frappe.db.get_value.return_value = "CUST-1"
		frappe.get_all.return_value = ["buyer@example.com", "abc@guest.invalid"]
		yield SimpleNamespace(frappe=frappe, verify=verify, sign=sign)


def test_the_link_names_the_order_and_expires_in_the_days_the_setting_gives(site):
	link = module.order_link("SO-1")

	assert link == f"https://shop.test/guest-order?order=SO-1&exp={NOW + 60 * 24 * 60 * 60}&_signature=SIG"


def test_a_valid_link_signs_a_guest_in_as_the_orders_shopper_and_shows_the_order(site):
	module.open_order("SO-1", str(NOW + 10))

	site.frappe.local.login_manager.login_as.assert_called_once_with("abc@guest.invalid")
	assert site.frappe.local.response == {"type": "redirect", "location": "/orders/SO-1"}


def test_a_link_past_its_expiry_is_refused(site):
	module.open_order("SO-1", str(NOW - 1))

	site.frappe.local.login_manager.login_as.assert_not_called()
	site.frappe.respond_as_web_page.assert_called_once()
	assert site.frappe.respond_as_web_page.call_args.kwargs["http_status_code"] == 403


def test_a_bad_signature_is_left_to_frappes_own_refusal(site):
	site.verify.return_value = False

	module.open_order("SO-1", str(NOW + 10))

	site.frappe.local.login_manager.login_as.assert_not_called()
	assert site.frappe.local.response == {"http_status_code": 403}


def test_an_order_of_a_real_customer_is_refused_even_with_a_valid_signature(site):
	site.frappe.get_all.return_value = ["buyer@example.com"]

	module.open_order("SO-1", str(NOW + 10))

	site.frappe.local.login_manager.login_as.assert_not_called()
	site.frappe.respond_as_web_page.assert_called_once()


def test_an_expiry_that_is_not_a_number_is_refused(site):
	module.open_order("SO-1", "tomorrow")

	site.frappe.respond_as_web_page.assert_called_once()


def test_someone_signed_in_who_may_read_the_order_stays_signed_in_as_they_are(site):
	site.frappe.session.user = "buyer@example.com"
	site.frappe.has_website_permission.return_value = True

	module.open_order("SO-1", str(NOW + 10))

	site.frappe.local.login_manager.login_as.assert_not_called()
	assert site.frappe.local.response["location"] == "/orders/SO-1"


def test_someone_signed_in_who_may_not_read_the_order_is_signed_in_as_its_shopper(site):
	site.frappe.session.user = "other@example.com"
	site.frappe.has_website_permission.return_value = False

	module.open_order("SO-1", str(NOW + 10))

	site.frappe.local.login_manager.login_as.assert_called_once_with("abc@guest.invalid")


def test_the_order_page_link_is_given_only_to_the_shopper_who_owns_the_order(site):
	with mock.patch.object(module, "require_shopper", return_value="abc@guest.invalid"):
		assert module.get_order_link("SO-1").startswith("https://shop.test/guest-order?order=SO-1")

	with (
		mock.patch.object(module, "require_shopper", return_value="zzz@guest.invalid"),
		pytest.raises(Denied),
	):
		module.get_order_link("SO-1")

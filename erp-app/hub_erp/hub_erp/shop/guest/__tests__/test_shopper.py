# License: MIT

import re
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import shopper as module


class Denied(Exception):
	pass


class Invalid(Exception):
	pass


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "guest_checkout_enabled", return_value=True) as enabled,
		mock.patch.object(module, "get_party") as get_party,
		mock.patch.object(module, "guest_customer_group", return_value="Guests") as group,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.PermissionError = Denied
		frappe.throw.side_effect = lambda message, exc=Exception: (_ for _ in ()).throw(exc(message))
		frappe.session = SimpleNamespace(user="Guest")
		frappe.ValidationError = Invalid
		get_party.return_value = SimpleNamespace(name="CUST-1")
		yield SimpleNamespace(frappe=frappe, enabled=enabled, get_party=get_party, group=group)


@pytest.mark.parametrize(
	("user", "expected"),
	[
		("0123456789abcdef01234567@guest.invalid", True),
		("0123456789ABCDEF01234567@GUEST.INVALID", True),
		("buyer@example.com", False),
		("buyer@guest.invalid.example.com", False),
		("Guest", False),
		(None, False),
	],
)
def test_only_an_address_at_the_reserved_domain_is_a_shopper(user, expected):
	assert module.is_shopper(user) is expected


def test_a_new_shopper_address_is_96_random_bits_at_the_reserved_domain():
	first, second = module.new_shopper_email(), module.new_shopper_email()

	assert re.fullmatch(r"[0-9a-f]{24}@guest\.invalid", first)
	assert first != second


def test_a_shopper_is_a_website_user_with_the_customer_role_and_no_password_or_mail(site):
	email = module.make_shopper()

	(doc,), _ = site.frappe.get_doc.call_args
	name = email.split("@")[0]
	assert doc["email"] == email
	assert doc["username"] == name
	assert doc["last_name"] == name[:6]
	assert doc["user_type"] == "Website User"
	assert doc["send_welcome_email"] == 0
	assert doc["roles"] == [{"role": "Customer"}]
	site.frappe.get_doc.return_value.insert.assert_called_once_with(ignore_permissions=True)


def test_the_shoppers_customer_is_webshops_own_and_is_put_in_the_guest_group(site):
	email = module.make_shopper()

	site.get_party.assert_called_once_with(email)
	site.frappe.db.set_value.assert_called_once_with("Customer", "CUST-1", "customer_group", "Guests")


def test_without_a_guest_group_the_customer_keeps_webshops_default_group(site):
	site.group.return_value = None

	module.make_shopper()

	site.frappe.db.set_value.assert_not_called()


def test_start_signs_a_guest_in_as_a_new_shopper(site):
	with mock.patch.object(module, "make_shopper", return_value="abc@guest.invalid"):
		result = module.start()

	assert result == {"started": True}
	site.frappe.local.login_manager.login_as.assert_called_once_with("abc@guest.invalid")


def test_start_hands_a_guest_to_the_login_page_when_frappes_cap_on_new_users_is_hit(site):
	with mock.patch.object(module, "make_shopper", side_effect=Invalid("Throttled")):
		assert module.start() == {"started": False}

	site.frappe.local.login_manager.login_as.assert_not_called()


def test_start_does_nothing_when_guest_checkout_is_off(site):
	site.enabled.return_value = False

	assert module.start() == {"started": False}
	site.frappe.local.login_manager.login_as.assert_not_called()


def test_start_does_nothing_for_someone_signed_in(site):
	site.frappe.session.user = "buyer@example.com"

	assert module.start() == {"started": False}
	site.frappe.get_doc.assert_not_called()


def test_require_shopper_refuses_a_real_customer_and_a_guest(site):
	for user in ("buyer@example.com", "Guest"):
		site.frappe.session.user = user
		with pytest.raises(Denied):
			module.require_shopper()


def test_require_shopper_returns_the_shoppers_name(site):
	site.frappe.session.user = "abc@guest.invalid"

	assert module.require_shopper() == "abc@guest.invalid"

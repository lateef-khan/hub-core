# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import details as module
from hub_erp.shop.guest.details import InvalidDetails
from hub_erp.shop.guest.types.guest_details import GuestDetails
from hub_erp.shop.guest.types.guest_place import GuestPlace

SHIPPING = {
	"line1": "12 Oak Street",
	"line2": "Unit 4",
	"city": "Austin",
	"state": "TX",
	"pincode": "78701",
	"country": "United States",
}


def form(**changes):
	raw = {
		"email": "Ann.Lee@Example.com ",
		"full_name": " Ann Lee",
		"phone": "512-555-0100",
		"company_name": "",
		"shipping": SHIPPING,
		"billing_same": 1,
	}
	return {**raw, **changes}


@pytest.fixture(autouse=True)
def plain_text():
	with mock.patch.object(module, "_", side_effect=lambda text: text):
		yield


def test_a_filled_form_becomes_details_with_the_email_lower_cased_and_trimmed():
	assert module.parse_details(form()) == GuestDetails(
		email="ann.lee@example.com",
		full_name="Ann Lee",
		phone="512-555-0100",
		company_name="",
		shipping=GuestPlace(
			line1="12 Oak Street",
			line2="Unit 4",
			city="Austin",
			state="TX",
			pincode="78701",
			country="United States",
		),
		billing=None,
	)


@pytest.mark.parametrize(
	"email", ["", "ann", "ann@", "ann@example", "ann lee@example.com", "ann@guest.invalid", None, 5]
)
def test_an_email_that_cannot_be_right_is_refused(email):
	with pytest.raises(InvalidDetails, match="Enter a valid email address."):
		module.parse_details(form(email=email))


def test_the_name_and_the_phone_are_needed():
	with pytest.raises(InvalidDetails, match="Enter your name."):
		module.parse_details(form(full_name="  "))
	with pytest.raises(InvalidDetails, match="Enter a phone number."):
		module.parse_details(form(phone=""))


@pytest.mark.parametrize("missing", ["line1", "city", "country"])
def test_the_shipping_address_needs_a_street_a_city_and_a_country(missing):
	with pytest.raises(InvalidDetails, match="The shipping address needs a street, a city and a country."):
		module.parse_details(form(shipping={**SHIPPING, missing: ""}))


def test_a_separate_billing_address_is_read_and_checked_the_same_way():
	billing = {**SHIPPING, "line1": "PO Box 9"}

	parsed = module.parse_details(form(billing_same=0, billing=billing))

	assert parsed.billing == GuestPlace(
		line1="PO Box 9", line2="Unit 4", city="Austin", state="TX", pincode="78701", country="United States"
	)
	with pytest.raises(InvalidDetails, match="The billing address needs"):
		module.parse_details(form(billing_same=0, billing={**billing, "city": ""}))


def test_the_billing_address_is_ignored_while_billing_is_the_same():
	assert module.parse_details(form(billing_same=1, billing={"line1": ""})).billing is None


def test_a_field_longer_than_140_characters_is_refused_and_not_cut():
	with pytest.raises(InvalidDetails, match="Full Name can have up to 140 characters."):
		module.parse_details(form(full_name="x" * 141))


def test_an_address_field_longer_than_140_characters_names_the_field_and_the_address():
	with pytest.raises(InvalidDetails, match="City in the shipping address can have up to 140 characters."):
		module.parse_details(form(shipping={**SHIPPING, "city": "x" * 141}))


@pytest.mark.parametrize(
	"changes",
	[
		{"phone": 5551234},
		{"shipping": {**SHIPPING, "line2": 4}},
		{"fax": "512-555-0101"},
		{"shipping": {**SHIPPING, "county": "Travis"}},
	],
)
def test_a_value_that_is_not_text_or_a_field_the_form_does_not_have_is_refused(changes):
	with pytest.raises(
		InvalidDetails, match="Your details could not be read. Reload the page and try again."
	):
		module.parse_details(form(**changes))


def test_something_that_is_not_a_form_is_refused():
	with pytest.raises(InvalidDetails):
		module.parse_details("ann@example.com")


class Deadlock(Exception):
	"""Stands in for `frappe.QueryDeadlockError`."""


class FakeRow(SimpleNamespace):
	def update(self, values):
		vars(self).update(values)


class FakeContact:
	"""A guest's Contact, with the phone rules of the framework's Contact (`frappe/contacts/doctype/contact/contact.py`):
	`save` runs `validate`, and `validate` sets `phone` and `mobile_no` from the rows in `phone_nos`, blank when
	there are none."""

	def __init__(self):
		self.phone_nos = []
		self.phone = ""
		self.mobile_no = ""

	def add_phone(self, phone, is_primary_phone=0, is_primary_mobile_no=0, autosave=False):
		self.phone_nos.append(
			FakeRow(phone=phone, is_primary_phone=is_primary_phone, is_primary_mobile_no=is_primary_mobile_no)
		)
		if autosave:
			self.save(ignore_permissions=True)

	def save(self, **_kwargs):
		for fieldname in ("phone", "mobile_no"):
			primary = [row.phone for row in self.phone_nos if getattr(row, f"is_primary_{fieldname}")]
			setattr(self, fieldname, primary[0] if primary else "")


def webshop_update_party(contact, fullname, company_name=None, mobile_no=None, phone=None):
	"""The Contact part of Webshop's `update_party` (`webshop/shopping_cart/cart.py`): it sets the two fields,
	then saves the Contact."""
	contact.mobile_no = mobile_no
	contact.phone = phone
	contact.save()


@pytest.fixture
def site():
	"""A shopper in session with one item in the cart, and Webshop's functions as mocks."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "require_shopper", return_value="abc@guest.invalid"),
		mock.patch.object(module, "get_party") as get_party,
		mock.patch.object(module, "_get_cart_quotation") as cart,
		mock.patch.object(module, "update_party") as update_party,
		mock.patch.object(module, "update_cart_address") as update_cart_address,
	):
		frappe.QueryDeadlockError = Deadlock
		frappe.throw.side_effect = lambda message, *_: (_ for _ in ()).throw(Exception(message))
		frappe.parse_json.side_effect = lambda value: value
		frappe.db.exists.return_value = True
		frappe.get_all.return_value = []
		contact = FakeContact()

		def get_doc(doctype_or_values, name=None):
			if doctype_or_values == "Contact":
				return contact
			values = doctype_or_values
			return SimpleNamespace(save=mock.Mock(), name=f"ADDR-{values['address_type']}", **values)

		frappe.get_doc.side_effect = get_doc
		update_party.side_effect = lambda *args, **kwargs: webshop_update_party(contact, *args, **kwargs)
		get_party.return_value = SimpleNamespace(name="CUST-1", customer_group="Individual")
		cart.return_value = mock.MagicMock(get=lambda key: [object()])
		yield SimpleNamespace(
			frappe=frappe,
			cart=cart,
			update_party=update_party,
			update_cart_address=update_cart_address,
			contact=contact,
		)


def test_saving_the_details_puts_the_email_on_the_shoppers_own_customer_and_the_name_on_its_contact(site):
	module.save_details(form())

	site.frappe.db.set_value.assert_called_once_with(
		"Customer", "CUST-1", "hub_erp_guest_email", "ann.lee@example.com"
	)
	site.update_party.assert_called_once_with("Ann Lee", None)


def test_the_guests_phone_is_still_on_their_contact_after_the_details_are_saved(site):
	module.save_details(form())

	assert (site.contact.phone, site.contact.mobile_no) == ("512-555-0100", "512-555-0100")


def test_saving_the_details_again_with_another_phone_replaces_the_number(site):
	module.save_details(form())
	module.save_details(form(phone="512-555-0199"))

	assert (site.contact.phone, site.contact.mobile_no) == ("512-555-0199", "512-555-0199")
	assert len(site.contact.phone_nos) == 1


def new_addresses(site):
	return [call.args[0] for call in site.frappe.get_doc.call_args_list if isinstance(call.args[0], dict)]


def test_billing_the_same_as_shipping_gets_a_billing_copy_of_the_shipping_address(site):
	module.save_details(form())

	site.update_cart_address.assert_has_calls(
		[mock.call("shipping", "ADDR-Shipping"), mock.call("billing", "ADDR-Billing")]
	)
	billing = new_addresses(site)[1]
	assert billing["address_type"] == "Billing"
	assert billing["address_line1"] == "12 Oak Street"


def test_a_separate_billing_address_is_its_own_address(site):
	module.save_details(form(billing_same=0, billing={**SHIPPING, "line1": "PO Box 9"}))

	billing = new_addresses(site)[1]
	assert billing["address_line1"] == "PO Box 9"


def test_a_deadlock_with_the_contact_job_is_retried_once_and_the_details_are_saved(site):
	# The framework's own create_contact job runs after the guest User is made, and the first save can lose the race.
	site.update_party.side_effect = [Deadlock(), None]

	assert module.save_details(form()) == {"ready": True}

	assert site.update_party.call_count == 2
	site.frappe.db.rollback.assert_called_once_with()


def test_a_second_deadlock_is_not_hidden(site):
	site.update_party.side_effect = Deadlock()

	with pytest.raises(Deadlock):
		module.save_details(form())

	assert site.update_party.call_count == 2


def test_an_empty_cart_is_refused_before_anything_is_written(site):
	site.cart.return_value = mock.MagicMock(get=lambda key: [])

	with pytest.raises(Exception, match="Your cart is empty."):
		module.save_details(form())

	site.frappe.db.set_value.assert_not_called()


def test_a_country_that_is_not_in_the_list_is_refused(site):
	site.frappe.db.exists.return_value = False

	with pytest.raises(Exception, match="Choose a country from the list."):
		module.save_details(form())


def test_bad_details_become_a_message_for_the_guest(site):
	with pytest.raises(Exception, match="Enter a valid email address."):
		module.save_details(form(email="nope"))


def test_details_are_ready_only_with_the_email_and_both_addresses_on_the_cart():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_value.side_effect = [
			"ann@example.com",
			SimpleNamespace(shipping_address_name="A-1", customer_address="A-2"),
		]
		assert module.details_ready("CUST-1") is True

		frappe.db.get_value.side_effect = [
			"ann@example.com",
			SimpleNamespace(shipping_address_name=None, customer_address="A-2"),
		]
		assert module.details_ready("CUST-1") is False

		frappe.db.get_value.side_effect = [None]
		assert module.details_ready("CUST-1") is False
		assert module.details_ready(None) is False

# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import details as module
from hub_erp.shop.guest.details import Details, InvalidDetails, Place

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
	with (
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "cint", side_effect=lambda value: int(value or 0)),
	):
		yield


def test_a_filled_form_becomes_details_with_the_email_lower_cased_and_trimmed():
	assert module.parse_details(form()) == Details(
		email="ann.lee@example.com",
		full_name="Ann Lee",
		phone="512-555-0100",
		company_name="",
		shipping=Place("12 Oak Street", "Unit 4", "Austin", "TX", "78701", "United States"),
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

	assert parsed.billing == Place("PO Box 9", "Unit 4", "Austin", "TX", "78701", "United States")
	with pytest.raises(InvalidDetails, match="The billing address needs"):
		module.parse_details(form(billing_same=0, billing={**billing, "city": ""}))


def test_the_billing_address_is_ignored_while_billing_is_the_same():
	assert module.parse_details(form(billing_same=1, billing={"line1": ""})).billing is None


def test_a_field_is_cut_to_140_characters():
	assert len(module.parse_details(form(full_name="x" * 500)).full_name) == 140


def test_something_that_is_not_a_form_is_refused():
	with pytest.raises(InvalidDetails):
		module.parse_details("ann@example.com")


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
		frappe.throw.side_effect = lambda message, *_: (_ for _ in ()).throw(Exception(message))
		frappe.parse_json.side_effect = lambda value: value
		frappe.db.exists.return_value = True
		frappe.get_all.return_value = []
		frappe.get_doc.side_effect = lambda values: SimpleNamespace(
			save=mock.Mock(), name=f"ADDR-{values['address_type']}", **values
		)
		get_party.return_value = SimpleNamespace(name="CUST-1", customer_group="Individual")
		cart.return_value = mock.MagicMock(get=lambda key: [object()])
		yield SimpleNamespace(
			frappe=frappe,
			cart=cart,
			update_party=update_party,
			update_cart_address=update_cart_address,
		)


def test_saving_the_details_puts_the_email_on_the_shoppers_own_customer_and_the_name_on_its_contact(site):
	module.save_details(form())

	site.frappe.db.set_value.assert_called_once_with(
		"Customer", "CUST-1", "hub_erp_guest_email", "ann.lee@example.com"
	)
	site.update_party.assert_called_once_with("Ann Lee", None, mobile_no="512-555-0100", phone="512-555-0100")


def test_billing_the_same_as_shipping_gets_a_billing_copy_of_the_shipping_address(site):
	module.save_details(form())

	site.update_cart_address.assert_has_calls(
		[mock.call("shipping", "ADDR-Shipping"), mock.call("billing", "ADDR-Billing")]
	)
	billing = site.frappe.get_doc.call_args_list[1].args[0]
	assert billing["address_type"] == "Billing"
	assert billing["address_line1"] == "12 Oak Street"


def test_a_separate_billing_address_is_its_own_address(site):
	module.save_details(form(billing_same=0, billing={**SHIPPING, "line1": "PO Box 9"}))

	billing = site.frappe.get_doc.call_args_list[1].args[0]
	assert billing["address_line1"] == "PO Box 9"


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

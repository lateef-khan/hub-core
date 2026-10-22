# License: MIT

from types import SimpleNamespace

import pytest

from hub_erp.service.desk import search as module


@pytest.mark.parametrize(
	("numbers", "expected"),
	[
		(["+1 512 555 0142"], "15125550142 5125550142"),
		(["(512) 555-0142"], "5125550142"),
		(["512.555.0142", "+1 512 555 0142"], "5125550142 15125550142"),
		(["+44 20 7946 0958"], "442079460958 2079460958"),
		(["ext", "", None], ""),
	],
)
def test_a_number_is_searchable_as_digits(numbers, expected):
	assert module.digits_of(*numbers) == expected


def document(doctype, **fields):
	doc = SimpleNamespace(doctype=doctype, **fields)
	doc.get = lambda field: getattr(doc, field, None)
	doc.set = lambda field, value: setattr(doc, field, value)
	return doc


def test_a_customer_takes_the_mobile_number_of_its_primary_contact():
	customer = document("Customer", mobile_no="+1 512 555 0142")

	module.fill_phone_digits(customer)

	assert customer.phone_digits == "15125550142 5125550142"


def test_a_contact_takes_every_number_it_has_once():
	rows = [
		document("Contact Phone", phone="415-555-0177"),
		document("Contact Phone", phone="+1 512 555 0142"),
	]
	contact = document("Contact", mobile_no="+1 512 555 0142", phone="512 555 0199", phone_nos=rows)

	module.fill_phone_digits(contact)

	assert contact.phone_digits == "15125550142 5125550142 5125550199 4155550177"

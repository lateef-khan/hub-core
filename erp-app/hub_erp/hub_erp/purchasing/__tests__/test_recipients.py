# License: MIT

import re
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import recipients as module


def frappe_split_emails(text):
	"""`split_emails` of the framework version 16: a tab or new line becomes a space, then it splits on commas outside quotes."""
	flat = re.sub(r"[\t\n\r]", " ", text or "")
	return [part.strip() for part in re.split(r'[,\n](?=(?:[^"]|"[^"]*")*$)', flat) if part.strip()]


@pytest.fixture(autouse=True)
def frappe_emails():
	with mock.patch.object(module, "split_emails", side_effect=frappe_split_emails):
		yield


# Two suppliers' Contacts. Each Contact is (name, email, purchase_order_email, the suppliers it is linked to).
CONTACTS = [
	("Ann", "ann@dyaco.example", "To", ["Dyaco"]),
	("Bob", "bob@dyaco.example", "To", ["Dyaco"]),
	("Cy", "cy@dyaco.example", "CC", ["Dyaco"]),
	("Di", "di@dyaco.example", "", ["Dyaco"]),
	("Ed", None, "To", ["Dyaco"]),
	("Fay", "fay@other.example", "To", ["Other Supplier"]),
]


@pytest.fixture
def site():
	"""A site with the Contacts above. `get_all` answers the two queries `supplier_recipients` makes."""
	with mock.patch.object(module, "frappe") as frappe:

		def get_all(doctype, filters=None, fields=None, pluck=None, order_by=None):
			if doctype == "Dynamic Link":
				assert (filters["parenttype"], filters["link_doctype"]) == ("Contact", "Supplier")
				return [name for name, _email, _mark, linked in CONTACTS if filters["link_name"] in linked]
			assert doctype == "Contact"
			wanted = set(filters["name"][1])
			marks = set(filters["purchase_order_email"][1])
			return [
				_FrappeDict(email_id=email, purchase_order_email=mark)
				for name, email, mark, _linked in CONTACTS
				if name in wanted and mark in marks
			]

		def get_value(doctype, name, fieldname):
			assert (doctype, fieldname) == ("Contact", "purchase_order_email")
			return next((mark for contact, _email, mark, _linked in CONTACTS if contact == name), None)

		frappe.get_all.side_effect = get_all
		frappe.db.get_value.side_effect = get_value
		yield frappe


class _FrappeDict(dict):
	__getattr__ = dict.get


def _po(supplier="Dyaco", contact_person=None, contact_email=None):
	return SimpleNamespace(supplier=supplier, contact_person=contact_person, contact_email=contact_email)


def test_a_po_with_only_its_own_contact_sends_to_it():
	recipients = module.collect_recipients("ann@dyaco.example", None, [])
	assert (recipients.to, recipients.cc) == (("ann@dyaco.example",), ())


def test_contacts_marked_to_and_cc_make_the_lists_and_the_pos_own_contact_is_in_to(site):
	recipients = module.supplier_recipients(_po(contact_email="zed@dyaco.example"))
	assert recipients.to == ("zed@dyaco.example", "ann@dyaco.example", "bob@dyaco.example")
	assert recipients.cc == ("cy@dyaco.example",)


def test_a_contact_marked_to_who_is_also_the_pos_own_contact_is_listed_once(site):
	recipients = module.supplier_recipients(_po(contact_email="ANN@dyaco.example"))
	assert recipients.to == ("ANN@dyaco.example", "bob@dyaco.example")


def test_the_pos_own_contact_marked_cc_goes_to_cc_only():
	recipients = module.collect_recipients(
		"cy@dyaco.example", "CC", [("ann@dyaco.example", "To"), ("cy@dyaco.example", "CC")]
	)
	assert (recipients.to, recipients.cc) == (("ann@dyaco.example",), ("cy@dyaco.example",))


def test_the_pos_own_contact_follows_its_mark_on_the_site(site):
	marked_cc = module.supplier_recipients(_po(contact_person="Cy", contact_email="cy@dyaco.example"))
	assert marked_cc.to == ("ann@dyaco.example", "bob@dyaco.example")
	assert marked_cc.cc == ("cy@dyaco.example",)
	blank = module.supplier_recipients(_po(contact_person="Di", contact_email="di@dyaco.example"))
	assert blank.to == ("di@dyaco.example", "ann@dyaco.example", "bob@dyaco.example")
	assert blank.cc == ("cy@dyaco.example",)


def test_an_address_in_to_is_never_also_in_cc():
	recipients = module.collect_recipients(
		None, None, [("ann@dyaco.example", "To"), ("Ann@Dyaco.example", "CC"), ("cy@dyaco.example", "CC")]
	)
	assert (recipients.to, recipients.cc) == (("ann@dyaco.example",), ("cy@dyaco.example",))


def test_a_contact_with_no_email_or_no_mark_is_skipped(site):
	recipients = module.supplier_recipients(_po())
	assert "di@dyaco.example" not in recipients.to + recipients.cc
	assert all(recipients.to + recipients.cc)


def test_a_contact_of_another_supplier_is_never_used(site):
	recipients = module.supplier_recipients(_po(supplier="Dyaco"))
	assert "fay@other.example" not in recipients.to + recipients.cc
	other = module.supplier_recipients(_po(supplier="Other Supplier"))
	assert other.to == ("fay@other.example",)


def test_a_supplier_with_no_contacts_and_a_po_with_no_contact_has_nobody(site):
	recipients = module.supplier_recipients(_po(supplier="Nobody Inc"))
	assert (recipients.to, recipients.cc) == ((), ())

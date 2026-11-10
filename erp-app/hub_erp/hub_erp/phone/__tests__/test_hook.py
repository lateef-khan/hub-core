# License: MIT
"""The seam is the two hooks, `clean_phone_numbers` and `keep_primary_numbers`, called the way Frappe calls them: with
a document that has a meta, child rows and `has_value_changed`. A stand-in document keeps the tests to those. The stored
numbers come from `phonenumbers` and Frappe's Phone field (see shared/__tests__/test_phone.py)."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.phone import hook as module

DESK_SAVE = "frappe.desk.form.save.savedocs"
SHOP_CALLS = (
	"webshop.webshop.shopping_cart.cart.update_party",
	"hub_erp.shop.guest.details.save_details",
)
NOT_A_PERSON = (
	None,
	"frappe.client.insert",
	"frappe.client.save",
	"frappe.core.doctype.data_import.data_import.form_start_import",
)


class Refused(Exception):
	pass


def field(fieldname, fieldtype="Data", options=None):
	return SimpleNamespace(fieldname=fieldname, fieldtype=fieldtype, options=options, is_virtual=0)


PHONE = field("phone", options="Phone")
MOBILE = field("mobile_no", options="Phone")


class Record:
	"""A document, or a child row, as far as the hooks look at it. `saved` is its values before the save (None when
	it is new), as Frappe's `get_doc_before_save` has them."""

	def __init__(self, doctype, fields, saved=None, tables=None, **values):
		self.doctype = doctype
		self.meta = SimpleNamespace(
			fields=fields,
			get_table_fields=lambda: [SimpleNamespace(fieldname=name) for name in (tables or {})],
		)
		self.saved = saved
		self.tables = tables or {}
		self.__dict__.update(self.tables, **values)

	def get(self, fieldname):
		return self.tables[fieldname] if fieldname in self.tables else self.__dict__.get(fieldname)

	def set(self, fieldname, value):
		setattr(self, fieldname, value)

	def is_new(self):
		return self.saved is None

	def has_value_changed(self, fieldname):
		return self.saved is None or self.saved.get(fieldname) != self.get(fieldname)

	def append(self, fieldname, values):
		row = Record("Contact Phone", [PHONE], **values)
		self.tables[fieldname].append(row)
		return row


def contact(rows=(), saved=None, **values):
	return Record(
		"Contact",
		[MOBILE, field("phone", options="Phone")],
		saved=saved,
		tables={"phone_nos": list(rows)},
		**values,
	)


def number_row(phone, saved=None, **flags):
	return Record("Contact Phone", [PHONE], saved=saved, phone=phone, **flags)


@pytest.fixture
def site():
	"""A site in the United States; the request is a form save in the Desk unless a test says otherwise."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "home_region", return_value="US") as home_region,
	):
		frappe.flags = SimpleNamespace(in_import=False, in_patch=False, in_install=False, in_migrate=False)
		frappe.form_dict = {"cmd": DESK_SAVE}
		frappe.throw.side_effect = Refused
		yield SimpleNamespace(frappe=frappe, home_region=home_region)


def test_a_phone_field_of_the_document_is_rewritten_to_the_stored_form(site):
	doc = Record("Lead", [field("mobile_no", options="Phone")], mobile_no="(512) 555-0142")

	module.clean_phone_numbers(doc)

	assert doc.mobile_no == "+1-5125550142"


def test_a_phone_field_of_each_child_row_is_rewritten(site):
	rows = [number_row("512.555.0142"), number_row("+44 20 7946 0958")]
	doc = contact(rows)

	module.clean_phone_numbers(doc)

	assert [row.phone for row in rows] == ["+1-5125550142", "+44-2079460958"]


def test_a_field_of_the_phone_fieldtype_is_rewritten_too(site):
	doc = Record("Lead", [field("whatsapp", fieldtype="Phone")], whatsapp="512 555 0142")

	module.clean_phone_numbers(doc)

	assert doc.whatsapp == "+1-5125550142"


def test_a_field_that_is_not_marked_as_a_phone_is_left_alone(site):
	doc = Record(
		"Lead",
		[field("email_id", options="Email"), field("note"), field("serial", options="Barcode")],
		email_id="512 555 0142",
		note="512 555 0142",
		serial="512 555 0142",
	)

	module.clean_phone_numbers(doc)

	assert (doc.email_id, doc.note, doc.serial) == ("512 555 0142",) * 3


def test_a_blank_phone_stays_blank(site):
	doc = Record("Lead", [field("mobile_no", options="Phone")], mobile_no="")

	module.clean_phone_numbers(doc)

	assert doc.mobile_no == ""


def test_a_document_with_no_phone_field_asks_nothing(site):
	doc = Record("Sales Order", [field("title")], title="x")

	module.clean_phone_numbers(doc)

	site.home_region.assert_not_called()


@pytest.mark.parametrize("cmd", [DESK_SAVE, *SHOP_CALLS])
def test_a_number_a_person_typed_that_is_not_valid_is_refused(site, cmd):
	site.frappe.form_dict = {"cmd": cmd}
	doc = contact([number_row("555-0142")])

	with pytest.raises(Refused):
		module.clean_phone_numbers(doc)

	assert site.frappe.throw.call_args.kwargs["title"] == "Not a valid phone number"
	assert "555-0142" in site.frappe.throw.call_args.args[0]


@pytest.mark.parametrize("cmd", NOT_A_PERSON)
def test_a_number_that_is_not_valid_is_kept_as_typed_when_no_person_typed_it(site, cmd):
	site.frappe.form_dict = {"cmd": cmd} if cmd else {}
	rows = [number_row("555-0142"), number_row("(512) 555-0142")]
	doc = contact(rows)

	module.clean_phone_numbers(doc)

	assert [row.phone for row in rows] == ["555-0142", "+1-5125550142"]
	site.frappe.throw.assert_not_called()


@pytest.mark.parametrize("flag", ["in_import", "in_patch", "in_install", "in_migrate"])
def test_a_save_of_a_data_import_or_a_patch_keeps_a_bad_number_even_from_the_desk(site, flag):
	setattr(site.frappe.flags, flag, True)
	doc = contact([number_row("555-0142")])

	module.clean_phone_numbers(doc)

	site.frappe.throw.assert_not_called()


def test_a_bad_number_a_person_did_not_change_is_not_refused(site):
	row = number_row("555-0142", saved={"phone": "555-0142"})

	module.clean_phone_numbers(contact([row], saved={}))

	assert row.phone == "555-0142"
	site.frappe.throw.assert_not_called()


def test_a_good_number_a_person_did_not_change_is_still_rewritten(site):
	row = number_row("(512) 555-0142", saved={"phone": "(512) 555-0142"})

	module.clean_phone_numbers(contact([row], saved={}))

	assert row.phone == "+1-5125550142"


def test_every_bad_number_is_named_in_one_refusal(site):
	doc = contact([number_row("555-0142"), number_row("020 7946 0958")])

	with pytest.raises(Refused):
		module.clean_phone_numbers(doc)

	site.frappe.throw.assert_called_once()
	assert "555-0142" in site.frappe.throw.call_args.args[0]
	assert "020 7946 0958" in site.frappe.throw.call_args.args[0]


# --- a number written on the Contact itself ----------------------------------------------------------------------------


def test_a_number_written_on_a_contact_with_no_rows_gets_a_row_so_that_set_primary_does_not_blank_it(site):
	doc = contact(mobile_no="(512) 555-0142", phone="")

	module.keep_primary_numbers(doc)

	[row] = doc.phone_nos
	assert (row.phone, row.is_primary_mobile_no) == ("(512) 555-0142", 1)


def test_the_phone_of_a_contact_gets_a_row_with_the_primary_phone_flag(site):
	doc = contact(mobile_no="", phone="(512) 555-0142")

	module.keep_primary_numbers(doc)

	[row] = doc.phone_nos
	assert (row.phone, row.is_primary_phone) == ("(512) 555-0142", 1)


def test_a_number_that_is_in_a_row_in_another_form_takes_the_primary_flag_in_place_of_a_new_row(site):
	other = number_row("+1 303 555 0100", is_primary_mobile_no=1)
	same = number_row("5125550142", is_primary_mobile_no=0)
	doc = contact([other, same], mobile_no="+1 512 555 0142", saved={"mobile_no": "+1 303 555 0100"})

	module.keep_primary_numbers(doc)

	assert doc.phone_nos == [other, same]
	assert (other.is_primary_mobile_no, same.is_primary_mobile_no) == (0, 1)


def test_a_new_number_moves_the_primary_flag_to_its_own_row(site):
	old = number_row("+1 303 555 0100", is_primary_mobile_no=1)
	doc = contact([old], mobile_no="+1 512 555 0142", saved={"mobile_no": "+1 303 555 0100"})

	module.keep_primary_numbers(doc)

	new = doc.phone_nos[1]
	assert (old.is_primary_mobile_no, new.phone, new.is_primary_mobile_no) == (0, "+1 512 555 0142", 1)


def test_a_number_the_contact_already_had_is_not_written_again(site):
	row = number_row("+1 512 555 0142", is_primary_mobile_no=1)
	doc = contact([row], mobile_no="+1 512 555 0142", saved={"mobile_no": "+1 512 555 0142"})

	module.keep_primary_numbers(doc)

	assert doc.phone_nos == [row]


def test_a_contact_with_no_number_gets_no_row(site):
	doc = contact(mobile_no="", phone="")

	module.keep_primary_numbers(doc)

	assert doc.phone_nos == []

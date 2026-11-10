# License: MIT
"""One place for phone numbers: the `doc_events` "*" `before_validate` hook rewrites every phone field of every
DocType to the stored form (`shared/phone.py`), so the data, the display and the search all see one form.

A field is a phone when Frappe marks it as one: the type Phone, or the type Data with the option "Phone". The hook
reads the field list from the DocType's cached meta, on the document and on its child rows, so a DocType with no phone
field costs one pass over its fields and no database read. A number typed without a country code is read in the
country of System Settings.

A number that is not valid (`555-0142`, a UK number typed without its code) is refused only when a person typed it:

- a save from the Desk form (`frappe.desk.form.save.savedocs`, the command Frappe's own form sends), and
- a call of the shop's checkout (`webshop.*`, and `hub_erp.shop.*` for the guest checkout).

Any other save keeps the number as typed, and it can be found for clean-up (`phone not like '+%-%'`): a feed, a REST
call, the code of an app, Data Import (`frappe.flags.in_import`), a patch, an install, a migrate. The signal is the
command of the request (`frappe.form_dict.cmd`, which Frappe sets for every call of `/api/method`), and Frappe's own
flags for an import, a patch, an install and a migrate. A save in a background job has no command, so it is not a
person. Quick Entry and an edit in a list save through `frappe.client.*`, which an integration calls too, so they
keep a bad number as typed.

Only a number whose text changed is refused, so a person who saves a record that holds an old bad number is not
stopped by a number they did not touch. Frappe's own check of the type Phone (`validate_phone_number_with_country_code`)
still runs after this hook, on the stored form, which it accepts.
"""

import html

import frappe
from frappe import _

from hub_erp.shared.phone import home_region, normalize

PHONE = "Phone"
# The Desk form's save. A save through `frappe.client.save` is Quick Entry's, and an integration's too.
DESK_COMMANDS = ("frappe.desk.form.save.savedocs",)
SHOP_COMMANDS = ("webshop.", "hub_erp.shop.")
# Frappe's own flags for a save that no person typed.
BULK_FLAGS = ("in_import", "in_patch", "in_install", "in_migrate")

CONTACT_PHONES = "phone_nos"
# The Contact's copy of its primary numbers, and the flag of the row each is copied from (`Contact.set_primary`).
PRIMARY_FLAGS = {"mobile_no": "is_primary_mobile_no", "phone": "is_primary_phone"}


def phone_fieldnames(record) -> list[str]:
	return [
		df.fieldname
		for df in record.meta.fields
		if not df.is_virtual and (df.fieldtype == PHONE or (df.fieldtype == "Data" and df.options == PHONE))
	]


def typed_by_a_person() -> bool:
	if any(getattr(frappe.flags, flag, False) for flag in BULK_FLAGS):
		return False

	command = frappe.form_dict.get("cmd") or ""
	return command in DESK_COMMANDS or command.startswith(SHOP_COMMANDS)


def clean_phone_numbers(doc, method: str | None = None) -> None:
	"""The `before_validate` hook of every DocType."""
	targets = [(doc, phone_fieldnames(doc))]
	for table in doc.meta.get_table_fields():
		targets += [(row, phone_fieldnames(row)) for row in doc.get(table.fieldname) or []]
	targets = [(record, fieldnames) for record, fieldnames in targets if fieldnames]
	if not targets:
		return

	region = home_region()
	person = typed_by_a_person()
	refused = []
	for record, fieldnames in targets:
		for fieldname in fieldnames:
			typed = record.get(fieldname)
			if not typed:
				continue

			stored = normalize(typed, region)
			if stored:
				record.set(fieldname, stored)
			elif person and record.has_value_changed(fieldname):
				refused.append(typed)

	if refused:
		frappe.throw(
			_(
				"Not a valid phone number: {0}. Type it with its country code, for example +1 512 555 0142."
			).format(", ".join(html.escape(typed) for typed in refused)),
			title=_("Not a valid phone number"),
			exc=frappe.InvalidPhoneNumberError,
		)


def keep_primary_numbers(contact, method: str | None = None) -> None:
	"""The `before_validate` hook of Contact: a number written on the Contact itself (`mobile_no`, `phone`) goes into
	a row of its phone table and takes the primary flag there.

	Contact's own `validate` copies the primary row into `mobile_no` and `phone`, and blanks both when the Contact has
	no rows. So a number written on a Contact with no rows was lost on save: the shop's guest checkout
	(`webshop...cart.update_party`) writes the guest's phone this way. A number the Contact already had, in a row, in
	any form, only moves the flag to that row. It runs before the "*" hook above, which then cleans the new row.
	"""
	region = None
	for fieldname, flag in PRIMARY_FLAGS.items():
		number = contact.get(fieldname)
		if not number or not (contact.is_new() or contact.has_value_changed(fieldname)):
			continue

		region = region or home_region()
		wanted = normalize(number, region) or number
		rows = contact.get(CONTACT_PHONES)
		row = next((row for row in rows if (normalize(row.phone, region) or row.phone) == wanted), None)
		row = row or contact.append(CONTACT_PHONES, {"phone": number})
		for other in contact.get(CONTACT_PHONES):
			other.set(flag, 1 if other is row else 0)

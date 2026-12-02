# License: MIT
"""One place for phone numbers: the `doc_events` "*" `before_validate` hook rewrites every phone field of every
DocType to the stored form (`shared/phone.py`), so the data, the display and the search all see one form.

A field is a phone when the framework marks it as one: the type Phone, or the type Data with the option "Phone". The hook
reads the field list from the DocType's cached meta, on the document and on its child rows, so a DocType with no phone
field costs one pass over its fields and no database read. A number typed without a country code is read in the
country of System Settings.

A number that is not valid (`555-0142`, a UK number typed without its code) is refused only when a person typed it:

- a save from the Desk form (`frappe.desk.form.save.savedocs`, the command the framework's own form sends), and
- a call of the shop's checkout (`webshop.*`, and `hub_erp.shop.*` for the guest checkout).

Any other save keeps the number as typed, and it can be found for clean-up (`phone not like '+%-%'`): a feed, a REST
call, the code of an app, Data Import (`frappe.flags.in_import`), a patch, an install, a migrate. The signal is the
command of the request (`frappe.form_dict.cmd`, which the framework sets for every call of `/api/method`), and the framework's own
flags for an import, a patch, an install and a migrate. A save in a background job has no command, so it is not a
person. Quick Entry and an edit in a list save through `frappe.client.*`, which an integration calls too, so they
keep a bad number as typed.

Only a number whose text changed is refused, so a person who saves a record that holds an old bad number is not
stopped by a number they did not touch. The framework keeps the saved copy on the document only, not on its child rows, so a
row's saved number is found by the row's name in that copy; a row that is not in it is new. The framework's own check of the
type Phone (`validate_phone_number_with_country_code`) still runs after this hook, on the stored form, which it accepts.
"""

import html

import frappe
from frappe import _

from hub_erp.shared.phone import home_region, normalize

PHONE = "Phone"
# The Desk form's save. A save through `frappe.client.save` is Quick Entry's, and an integration's too.
DESK_COMMANDS = ("frappe.desk.form.save.savedocs",)
SHOP_COMMANDS = ("webshop.", "hub_erp.shop.")
# The framework's own flags for a save that no person typed.
BULK_FLAGS = ("in_import", "in_patch", "in_install", "in_migrate")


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
	targets = _phone_targets(doc)
	if not targets:
		return

	region = home_region()
	person = typed_by_a_person()
	refused = []
	for record, fieldnames, saved in targets:
		refused += _store_numbers(record, fieldnames, saved, region, person)

	if refused:
		frappe.throw(
			_(
				"Not a valid phone number: {0}. Type it with its country code, for example +1 512 555 0142."
			).format(", ".join(html.escape(typed) for typed in refused)),
			title=_("Not a valid phone number"),
			exc=frappe.InvalidPhoneNumberError,
		)


def _phone_targets(doc) -> list[tuple]:
	"""Each record of the save that has a phone field, the document and its child rows: `(record, fieldnames, saved)`,
	where `saved` is the record's saved copy (None for a new one)."""
	before = doc.get_doc_before_save()
	targets = [(doc, phone_fieldnames(doc), before)]
	for table in doc.meta.get_table_fields():
		saved_rows = {row.name: row for row in (before.get(table.fieldname) or [])} if before else {}
		targets += [
			(row, phone_fieldnames(row), saved_rows.get(row.name)) for row in doc.get(table.fieldname) or []
		]
	return [target for target in targets if target[1]]


def _store_numbers(record, fieldnames, saved, region, person) -> list[str]:
	"""Write each phone field of `record` in the stored form. Returns the numbers that are not valid and are refused:
	those a person typed or changed."""
	refused = []
	for fieldname in fieldnames:
		typed = record.get(fieldname)
		if not typed:
			continue

		stored = normalize(typed, region)
		if stored:
			record.set(fieldname, stored)
		elif person and (saved is None or saved.get(fieldname) != typed):
			refused.append(typed)
	return refused

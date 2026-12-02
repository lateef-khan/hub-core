# License: MIT
"""Typed attachments: every file attached to any document can say what kind of file it is and what language
it is in. Applied on every install and migrate of hub_erp (`hooks.py`); a second run saves nothing.

The framework's own File record already holds the link to its document: `attached_to_doctype`, `attached_to_name`
and `attached_to_field` (frappe/core/doctype/file/file.json), which the form sidebar lists by
(`frappe.desk.form.load.get_attachments`). So the type is two Custom Fields on File, and no new record links
a file to a document:

- File `document_type`: a Link to the staff-extendable list `File Document Type`.
- File `file_language`: a Link to the framework's Language. Blank means the file is not in one language. It is not
  named `language`: the framework fills a new record's field of that name from the user's language default (`en`).

The list starts with a few common types, once. A type that staff delete or rename is not made again.
The dialog that picks the type before a file is attached is `public/js/typed_attachments.js`.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FILE = "File"
FILE_DOCUMENT_TYPE = "File Document Type"
# A site default holding the number of the last batch of starting types hub_erp made ("1" on a site that
# only had the first batch).
TYPES_SEEDED = "hub_erp_file_document_types_seeded"

# The types a site starts with, in batches. Each batch is made once, so a site that already ran an earlier
# batch gets only the later ones. Staff add to the types, rename them and delete them in the list.
STARTING_TYPE_BATCHES = (
	("Owner manual", "Service manual", "Spec sheet", "Photo", "Drawing"),
	("Certificate", "Safety data sheet", "Contract"),
	("Proof of purchase",),
)
STARTING_TYPES = tuple(name for batch in STARTING_TYPE_BATCHES for name in batch)

CUSTOM_FIELDS = {
	FILE: [
		{
			"fieldname": "document_type",
			"fieldtype": "Link",
			"label": "Document Type",
			"options": FILE_DOCUMENT_TYPE,
			"insert_after": "attached_to_field",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"description": "What kind of file this is. Staff add types in the File Document Type list.",
		},
		{
			"fieldname": "file_language",
			"fieldtype": "Link",
			"label": "Language",
			"options": "Language",
			"insert_after": "document_type",
			"in_standard_filter": 1,
			"description": "The language of the file. Blank: not in one language.",
		},
	]
}


def apply_typed_attachments() -> list[str]:
	"""The `after_install` and `after_migrate` hook of hub_erp. Returns the types it made, or an empty list."""
	create_custom_fields(CUSTOM_FIELDS)
	return seed_types()


def seed_types() -> list[str]:
	"""Makes each batch of starting types once. A batch a site already ran is never made again."""
	seeded = int(frappe.db.get_default(TYPES_SEEDED) or 0)
	made = []
	for batch in STARTING_TYPE_BATCHES[seeded:]:
		for name in batch:
			if not frappe.db.exists(FILE_DOCUMENT_TYPE, name):
				frappe.get_doc({"doctype": FILE_DOCUMENT_TYPE, "document_type": name}).insert()
				made.append(name)
	if seeded < len(STARTING_TYPE_BATCHES):
		frappe.db.set_default(TYPES_SEEDED, str(len(STARTING_TYPE_BATCHES)))
	return made

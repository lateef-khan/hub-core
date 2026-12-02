# License: MIT
"""The custom fields of the framework's Integration Request, made on every install and migrate.

Integration Request is the framework's log of one call to another system: its service, Request ID, status (Queued,
Authorized, Completed, Cancelled, Failed), data, output, error and reference document. Hub Core's calls that are
tried again by themselves (the partner send, `shipping/partner_send.py`) need two things it lacks:

- `tries`: how many times the call was tried since it was last queued.
- `next_try_at`: when a failed call is tried again. Empty: no more automatic tries; a person uses Retry
  (`retry.py`).

It also gets one database index it lacks, on its own `request_id`: a person's action on a partner send locks that
send's calls (`partner_send.lock_calls`), and with the index the lock takes only those rows, not the whole table.

The framework's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, and `frappe.db.add_index` does nothing when the index is there, so a second run changes nothing. No
framework field is changed.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after

INTEGRATION_REQUEST = "Integration Request"
TRIES_FIELD = "tries"
NEXT_TRY_FIELD = "next_try_at"
REQUEST_ID_FIELD = "request_id"


def apply_integration_request_fields() -> None:
	"""The `after_install` and `after_migrate` hook of hub_erp."""
	create_custom_fields({INTEGRATION_REQUEST: after(integration_request_fields(), "status")})

	frappe.db.add_index(INTEGRATION_REQUEST, [REQUEST_ID_FIELD])


def integration_request_fields() -> list[dict]:
	return [
		{
			"fieldname": TRIES_FIELD,
			"fieldtype": "Int",
			"label": "Tries",
			"read_only": 1,
			"description": "Tries since the request was last queued.",
		},
		{
			"fieldname": NEXT_TRY_FIELD,
			"fieldtype": "Datetime",
			"label": "Next Try At",
			"read_only": 1,
			"search_index": 1,
			"description": "When a failed request is tried again. Empty: no more automatic tries; use Retry.",
		},
	]

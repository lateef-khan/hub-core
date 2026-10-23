# License: MIT
"""The RMA Types a site starts with: Refund, Replace and Repair, the three operations OCA's `rma` seeds, and Return,
so each outcome has a type from the start.

They are made once. A type that staff rename, disable or delete is not made again; to turn repair send-ins off,
disable the "Repair" type. Each seed is a row of `STARTING_TYPES`, in batches, so a later batch reaches a site
that already ran an earlier one.
"""

import frappe

RMA_TYPE = "RMA Type"
# A site default holding how many batches were made.
TYPES_SEEDED = "hub_erp_rma_types_seeded"

STARTING_TYPE_BATCHES = (
	(
		{"rma_type": "Refund", "outcome": "Refund", "receive_unit": 1},
		{"rma_type": "Replace", "outcome": "Replace", "receive_unit": 1},
		{"rma_type": "Repair", "outcome": "Repair"},
	),
	({"rma_type": "Return", "outcome": "Return"},),
)


def seed_types() -> list[str]:
	"""Makes each batch of starting types once. Returns the types it made."""
	seeded = int(frappe.db.get_default(TYPES_SEEDED) or 0)
	made = []
	for batch in STARTING_TYPE_BATCHES[seeded:]:
		for values in batch:
			if not frappe.db.exists(RMA_TYPE, values["rma_type"]):
				frappe.get_doc({"doctype": RMA_TYPE, **values}).insert()
				made.append(values["rma_type"])
	if seeded < len(STARTING_TYPE_BATCHES):
		frappe.db.set_default(TYPES_SEEDED, str(len(STARTING_TYPE_BATCHES)))
	return made

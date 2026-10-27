# License: MIT
"""The Resolution Types a site starts with, for "Solved remotely" on an Issue (`solve_remotely.py`).

They are made once. A type that staff rename, disable or delete is not made again.
"""

import frappe

RESOLUTION_TYPE = "Resolution Type"
# A site default: set once the starting types were made.
SEEDED = "hub_erp_resolution_types_seeded"

STARTING_TYPES = ("Reset or setting", "Guidance given", "Information given")


def seed_resolution_types() -> list[str]:
	"""Makes the starting types once. Returns the ones it made."""
	if frappe.db.get_default(SEEDED):
		return []
	made = []
	for name in STARTING_TYPES:
		if not frappe.db.exists(RESOLUTION_TYPE, name):
			frappe.get_doc({"doctype": RESOLUTION_TYPE, "resolution_type": name}).insert(
				ignore_permissions=True
			)
			made.append(name)
	frappe.db.set_default(SEEDED, "1")
	return made

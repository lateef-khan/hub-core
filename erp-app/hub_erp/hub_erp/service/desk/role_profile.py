# License: MIT
"""The Role Profile "Service Agent": the four ERPNext roles a person needs to take a customer's call and carry a
case through.

ERPNext spreads the work over four modules, and each gives its record to a different role: `Support Team` works
Issues, `Maintenance User` works Warranty Claims, `Projects User` works Tasks (the visits) and `Stock User` reads
Serial Nos. A user with only some of them is refused when making a Warranty Claim. The profile is data the company
owns (ADR 0011): it is made once, and the company edits or deletes it.
"""

import frappe

ROLE_PROFILE = "Service Agent"
ROLES = ("Support Team", "Maintenance User", "Projects User", "Stock User")


def make_role_profile() -> bool:
	"""Makes the Role Profile when the site has none of that name. Returns True when it made it."""
	if frappe.db.exists("Role Profile", ROLE_PROFILE):
		return False
	frappe.get_doc(
		{"doctype": "Role Profile", "role_profile": ROLE_PROFILE, "roles": [{"role": role} for role in ROLES]}
	).insert()
	return True

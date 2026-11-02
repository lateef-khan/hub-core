# License: MIT
"""The Role Profiles "Service Agent", "Technician" and "Service Manager". The Service Agent is the four ERPNext roles a person needs to take a
customer's call and carry a case through.

ERPNext spreads the work over four modules, and each gives its record to a different role: `Support Team` works
Issues, `Maintenance User` works Warranty Claims, `Projects User` works Tasks (the visits) and `Stock User` reads
Serial Nos. A user with only some of them is refused when making a Warranty Claim. The profile is data the company
owns (ADR 0011): it is made once, and the company edits or deletes it.
"""

import frappe

from hub_erp.service.settings import DEFAULT_APPROVER_ROLE

ROLE_PROFILE = "Service Agent"
ROLES = ("Support Team", "Maintenance User", "Projects User", "Stock User")

# The Role Profile "Technician": what a person needs for Field Service (`/field-service`). `Projects User` works Tasks and
# Timesheets, `Maintenance User` reads the Warranty Claim and the customer's Address and Contact, and `Stock User` reads
# the Customer and the Serial No. It is the Service Agent without the roles that work Issues.
TECHNICIAN_PROFILE = "Technician"
TECHNICIAN_ROLES = ("Maintenance User", "Projects User", "Stock User")

# The Role Profile "Service Manager": the Service Agent and the default Warranty Approver Role, so the person may override
# a claim's coverage (`warranty_gate.py`). Maintenance Manager is ERPNext's role for Warranty Claims and visits; it gives
# no right on manufacturing, which stays with Manufacturing Manager.
SERVICE_MANAGER_PROFILE = "Service Manager"
SERVICE_MANAGER_ROLES = (*ROLES, DEFAULT_APPROVER_ROLE)


def make_role_profile() -> bool:
	"""Makes the Role Profile when the site has none of that name. Returns True when it made it."""
	return make_profile(ROLE_PROFILE, ROLES)


def make_technician_profile() -> bool:
	"""Makes the Role Profile "Technician" when the site has none of that name. Returns True when it made it."""
	return make_profile(TECHNICIAN_PROFILE, TECHNICIAN_ROLES)


def make_service_manager_profile() -> bool:
	"""Makes the Role Profile "Service Manager" when the site has none of that name. Returns True when it made it."""
	return make_profile(SERVICE_MANAGER_PROFILE, SERVICE_MANAGER_ROLES)


def make_profile(name: str, roles: tuple[str, ...]) -> bool:
	if frappe.db.exists("Role Profile", name):
		return False
	frappe.get_doc(
		{"doctype": "Role Profile", "role_profile": name, "roles": [{"role": role} for role in roles]}
	).insert()
	return True

# License: MIT
"""Who sees and who changes a Warranty Claim's Coverage Override (its fields are at permlevel 1, `custom_fields.py`).

- The Warranty Approver Role of Support Settings (default: the table's `warranty_approver` row, `access/choices.py`) reads
  and writes them.
- The roles of the table's `override_readers` row (default Maintenance User, the people who work claims) and the AI
  agent's role read them, so they see why a line is free.

Each right is setup data, given once per role (the site default `GRANTED`): a company that takes one away in Role
Permissions Manager keeps it taken away. A new approver role named in Support Settings gets its rights when the settings
are saved (`on_support_settings_update`) and on the next migrate. A right is never taken from a role that was approver
before; the gate itself asks for the role in the setting (`warranty_gate.py`).
"""

import frappe
from frappe.permissions import add_permission

from hub_erp.access.choices import OVERRIDE_READERS, roles_for
from hub_erp.service import settings
from hub_erp.service.agent_access.rights import ROLE as AGENT_ROLE
from hub_erp.service.custom_fields import OVERRIDE_PERMLEVEL

WARRANTY_CLAIM = "Warranty Claim"
READ = ("read",)
READ_AND_WRITE = ("read", "write")
# A site default: the rights given so far, one "<role>:<rights>" per line.
GRANTED = "hub_erp_override_rights_granted"


def apply_override_rights() -> list[str]:
	"""Gives each role its rights on the override fields, once. Returns the roles it changed."""
	if not frappe.db.exists("DocType", WARRANTY_CLAIM):
		return []
	readers = (*roles_for(OVERRIDE_READERS), AGENT_ROLE)
	wanted = dict.fromkeys(readers, READ) | {settings.approver_role(): READ_AND_WRITE}
	granted = set(filter(None, (frappe.db.get_default(GRANTED) or "").split("\n")))
	changed = []
	for role, rights in wanted.items():
		key = f"{role}:{'+'.join(rights)}"
		if key in granted or not frappe.db.exists("Role", role):
			continue
		grant(role, rights)
		granted.add(key)
		changed.append(role)
	if changed:
		frappe.db.set_default(GRANTED, "\n".join(sorted(granted)))
	return changed


def on_support_settings_update(doc, method=None) -> None:
	"""The `on_update` hook of Support Settings: a new approver role gets its rights at once."""
	if doc.has_value_changed(settings.APPROVER_ROLE):
		apply_override_rights()


def grant(role: str, rights: tuple[str, ...]) -> None:
	"""Adds the rights to the role's row at the override's permlevel, making the row when there is none. Takes no right
	away."""
	row = {"parent": WARRANTY_CLAIM, "role": role, "permlevel": OVERRIDE_PERMLEVEL, "if_owner": 0}
	if not frappe.db.exists("Custom DocPerm", row):
		add_permission(WARRANTY_CLAIM, role, OVERRIDE_PERMLEVEL)
	perm = frappe.get_doc("Custom DocPerm", row)
	missing = {right: 1 for right in rights if not perm.get(right)}
	if missing:
		perm.update(missing)
		perm.save()
	frappe.clear_cache(doctype=WARRANTY_CLAIM)

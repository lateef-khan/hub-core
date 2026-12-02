# License: MIT
"""The first rights of an agent's new role, named by the company app (docs/erp-app/ai-agent-users.md).

A new agent role has no permission row, so the agent reads nothing. A company app names its agents' first rights
with a function under `hub_erp_agent_rights` in its hooks.py, which returns `{agent: {DocType: [rights]}}`, for
example `{"mail-drafter": {"Customer": ["read"]}}`. Each right is a level 0 right, written once per role and
DocType (the site default `GRANTED`): an admin who takes one away in Role Permissions Manager keeps it away. Hub Core
itself names no DocType. A DocType the site lacks is skipped and gets its right on a later run.
"""

from collections import defaultdict

import frappe

from hub_erp.access.rights import ALL_RIGHTS, grant
from hub_erp.ai_agents.identity import role_of
from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.types.setup_error import SetupError

HOOK = "hub_erp_agent_rights"
# A site default: the rights given so far, one "<role>:<DocType>:<right>" per line.
GRANTED = "hub_erp_agent_rights_granted"


def load_first_rights() -> dict[str, dict[str, list[str]]]:
	"""Every app's first rights together. Stops and names a right the framework does not have."""
	rights: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
	for function in hook_functions(HOOK):
		for agent, doctypes in function().items():
			for doctype, names in doctypes.items():
				unknown = [name for name in names if name not in ALL_RIGHTS]
				if unknown:
					raise SetupError(
						f"{HOOK} gives the agent {agent} the right {', '.join(unknown)} on {doctype}, which the ERP "
						f"does not have. Use one of: {', '.join(ALL_RIGHTS)}."
					)

				rights[agent][doctype].extend(name for name in names if name not in rights[agent][doctype])

	return rights


def grant_first_rights(rights: dict[str, dict[str, list[str]]], agents) -> list[str]:
	"""Gives each agent in `agents` the rights not given before. Returns the roles it changed."""
	granted = set(filter(None, (frappe.db.get_default(GRANTED) or "").split("\n")))
	changed = []
	for agent in agents:
		role = role_of(agent)
		for doctype, names in rights.get(agent, {}).items():
			missing = [name for name in names if f"{role}:{doctype}:{name}" not in granted]
			if not missing or not frappe.db.exists("DocType", doctype):
				continue

			grant(doctype, role, 0, missing)
			granted.update(f"{role}:{doctype}:{name}" for name in missing)
			changed.append(role)

	if changed:
		frappe.db.set_default(GRANTED, "\n".join(sorted(granted)))

	return list(dict.fromkeys(changed))

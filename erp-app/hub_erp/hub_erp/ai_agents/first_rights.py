# License: MIT
"""The first rights of an agent's new role, named by the company app (docs/erp-app/ai-agent-rights/first-rights.md).

A new agent role has no permission row, so the agent reads nothing. A company app names its agents' first rights in
two places in its hooks.py: the `rights` of an entry of `hub_erp_agents`, `{DocType: [rights]}`, a standard right or a
custom right (a Permission Type of the DocType); and, for an agent of `agents.yaml`, a function under
`hub_erp_agent_rights`, which returns `{agent: {DocType: [rights]}}` of standard rights. Each right is a level 0 right,
written once per role and DocType (the site default `GRANTED`): an admin who takes one away in Role Permissions Manager
keeps it away. Hub Core itself names no DocType. A DocType the site lacks is skipped and gets its right on a later run.
"""

from collections import defaultdict
from collections.abc import Sequence

import frappe

from hub_erp.access.rights import ALL_RIGHTS, grant
from hub_erp.ai_agents.agent_list import KEY as AGENT_LIST_KEY
from hub_erp.ai_agents.identity import role_of
from hub_erp.ai_agents.types.listed_agent import ListedAgent
from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.types.setup_error import SetupError

HOOK = "hub_erp_agent_rights"
# A site default: the rights given so far, one "<role>:<DocType>:<right>" per line.
GRANTED = "hub_erp_agent_rights_granted"


def load_first_rights(listed: Sequence[ListedAgent]) -> dict[str, dict[str, list[str]]]:
	"""Every app's first rights together: those of `hub_erp_agents` (`listed`), then those of `hub_erp_agent_rights`.
	Stops and names a right the framework does not have, or a custom right the DocType does not have on this site."""
	rights: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))

	for _app, entry in listed:
		for doctype, names in entry.rights.items():
			_check_entry_rights(entry.name, doctype, names)
			_add(rights[entry.name][doctype], names)

	for function in hook_functions(HOOK):
		for agent, doctypes in function().items():
			for doctype, names in doctypes.items():
				_check_hook_rights(agent, doctype, names)
				_add(rights[agent][doctype], names)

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


def _check_entry_rights(agent: str, doctype: str, names: list[str]) -> None:
	unknown = [name for name in names if name not in ALL_RIGHTS and not _custom_right(doctype, name)]

	if unknown:
		raise SetupError(
			f"{AGENT_LIST_KEY} gives the agent {agent} the right {', '.join(unknown)} on {doctype}, which is neither a "
			f"standard right ({', '.join(ALL_RIGHTS)}) nor a Permission Type of {doctype} on this site."
		)


def _check_hook_rights(agent: str, doctype: str, names: list[str]) -> None:
	unknown = [name for name in names if name not in ALL_RIGHTS]

	if unknown:
		raise SetupError(
			f"{HOOK} gives the agent {agent} the right {', '.join(unknown)} on {doctype}, which the ERP does not have. "
			f"Use one of: {', '.join(ALL_RIGHTS)}."
		)


def _custom_right(doctype: str, name: str) -> bool:
	"""Whether `name` is a custom right of `doctype` here. On a site that lacks the DocType it cannot be checked, and
	the DocType's rights are skipped anyway (`grant_first_rights`)."""
	if not frappe.db.exists("DocType", doctype):
		return True

	return bool(frappe.db.exists("Permission Type", {"doc_type": doctype, "perm_type": name}))


def _add(names: list[str], more: list[str]) -> None:
	names.extend(name for name in more if name not in names)

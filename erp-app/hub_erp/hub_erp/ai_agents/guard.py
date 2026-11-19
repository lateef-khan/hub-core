# License: MIT
"""What no AI agent user can ever do, whatever its role grants (docs/erp-app/ai-agent-users.md).

An agent reads text from strangers, and the text can tell the model to call any tool it has. So an agent user, and
only an agent user (`identity.py`), is held to these rules:

- G1, `refuse_outside_mcp_reads` (`auth_hooks`): its key works only for a POST to ERPNext's MCP endpoint, and a tool
  call must name a tool Frappe itself marks read-only (`readOnlyHint`). Frappe's own annotation decides, so a tool
  Frappe adds later is refused until Frappe marks it read-only. Frappe runs `auth_hooks` right after the key signs
  the user in; a `before_request` hook runs before the key is read.
- G2, `has_permission` and `query_conditions` (the `"*"` hooks, which Frappe runs for every DocType): its rights
  come only from its own role's rows at level 0. The automatic roles every user gets (`All`, `Guest`, `Desk User`)
  give it nothing, nor does a row with "If Owner": an agent makes no record. Frappe's own checks, such as User
  Permissions, still run on top. A hook can only take a right away, never give one.
- G3, `refuse_share_to_agent` (DocShare `validate`): no record is shared with an agent user, because a share skips
  the role's rows. A record shared with everyone is still readable by it.
- G4, `keep_own_role` (User `validate`): an agent user holds exactly its own role. An admin who adds System Manager
  or any other role to it is refused.
"""

import frappe
from frappe import _
from frappe.mcp.tools import registry
from frappe.permissions import get_roles, get_valid_perms

from hub_erp.ai_agents.identity import agent_of, role_of

MCP_PATH = "/api/v2/mcp"
TOOL_CALL = "tools/call"


def refuse_outside_mcp_reads() -> None:
	"""The `auth_hooks` hook (G1)."""
	if not agent_of(frappe.session.user):
		return

	if not _is_mcp_read(frappe.request):
		frappe.throw(_("An AI agent may only read through ERPNext's MCP tools."), frappe.PermissionError)


def _is_mcp_read(request) -> bool:
	if request.method != "POST" or request.path.rstrip("/") != MCP_PATH:
		return False

	payload = request.get_json(force=True, silent=True)
	if not isinstance(payload, dict) or not isinstance(payload.get("params", {}), dict):
		return False

	if payload.get("method") != TOOL_CALL:
		return True

	read_only = {tool.name for tool in registry() if tool.annotations.get("readOnlyHint")}
	return payload["params"].get("name") in read_only


def has_permission(doc, ptype: str | None = None, user: str | None = None) -> bool:
	"""The `has_permission` `"*"` hook (G2), for one record."""
	user = user or frappe.session.user
	if not agent_of(user):
		return True

	return _own_role_grants(user, doc.doctype, ptype or "read")


def query_conditions(user: str | None = None, doctype: str | None = None) -> str:
	"""The `permission_query_conditions` `"*"` hook (G2), for a list: no row at all when the agent's own role may
	not read the DocType."""
	user = user or frappe.session.user
	if not agent_of(user) or not doctype or _own_role_grants(user, doctype, "select"):
		return ""

	return "1=0"


def _own_role_grants(user: str, doctype: str, ptype: str) -> bool:
	own_roles = get_roles(user, with_standard=False)
	# An empty list would make Frappe read every role of the user, the automatic ones too.
	if not own_roles:
		return False

	# Frappe implies Select from Read.
	wanted = ("select", "read") if ptype == "select" else (ptype,)
	rows = get_valid_perms(doctype, user, roles=own_roles)
	return any(row.get(right) and not row.get("if_owner") for row in rows for right in wanted)


def refuse_share_to_agent(doc, method=None) -> None:
	"""The DocShare `validate` hook (G3)."""
	if agent_of(doc.user):
		frappe.throw(
			_(
				"{0} is an AI agent: give its role a right in Role Permissions Manager instead of a share."
			).format(doc.user),
			frappe.PermissionError,
		)


def keep_own_role(doc, method=None) -> None:
	"""The User `validate` hook (G4)."""
	agent = agent_of(doc.name)
	if not agent:
		return

	if [row.role for row in doc.roles] != [role_of(agent)]:
		frappe.throw(
			_("{0} is an AI agent: it holds only the role {1}. Give that role the rights it needs.").format(
				doc.name, role_of(agent)
			),
			frappe.PermissionError,
		)

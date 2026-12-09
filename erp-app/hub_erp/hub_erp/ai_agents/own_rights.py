"""An AI agent user may do only what its own roles allow (docs/erp-app/ai-agent-rights/own-roles.md).

The framework gives every System User the automatic roles `All` and `Desk User` at run time (`frappe.permissions.get_roles`).
They are not rows that can be taken away, and the framework's MCP endpoint refuses a user without `Desk User`. Between them
they may create Contacts, Addresses, Files, ToDos, Notes and more, so an agent's key could make those whatever its
own role said. And the framework shares each user's own User record with that user, with write, so the key could set the
agent user's password.

For an agent user (`identity.agent_of`) this module takes both away:

- `has_permission` (hooks.py, every DocType): a right on a record holds only when one of the user's own roles (every
  role but the framework's automatic ones) gives it at level 0. The rows are the DocType's permission rows as the framework reads
  them: Custom DocPerm in place of DocPerm, `if_owner`, and custom Permission Types.
- `permission_query_conditions` (hooks.py, every DocType): a list of a DocType its own roles may not read is empty;
  one they may read only on their own records shows only those. A child table lists only the rows of parent
  DocTypes its own roles may read.
- `install` (hooks.py `before_request` and `before_job`): no record shared with an agent user, or with everyone,
  counts for it. The framework looks for a share after its hooks have said no, so a hook alone cannot refuse one.

In an Ask AI run the agent also works for a person (`run_note.run_person`): a read of a record holds only when the
person may read it too (`frappe.has_permission` as the person), a print, email or share of a record holds only when
the person may read it, and a list holds only the rows both may read (the
person's own match conditions; for a child table, only the rows under parent records the person may list). A write
follows the agent's own roles alone.

A hook can only refuse what the framework would allow, never grant. Any other user gets an answer at once, with no database
read. A write that code makes with permission checks skipped is not checked at all, so a whitelisted method that
skips them must check the agent's rights itself.
"""

import functools

import frappe
from frappe import share
from frappe.desk.reportview import build_match_conditions
from frappe.permissions import get_role_permissions, get_roles
from frappe.utils import cint

from hub_erp.ai_agents.identity import agent_of
from hub_erp.ai_agents.run_note import run_person

REQUEST_KEY = "hub_erp_agent_own_rows"
PARENTS_KEY = "hub_erp_child_table_parents"
TABLE_FIELDS = ("Table", "Table MultiSelect")
NO_ROW = "1=0"
READS = ("read", "select")
REVEALS = ("print", "email", "share")
_MARK = "_hub_erp_no_shares_for_agents"


def has_permission(doc, ptype=None, user=None) -> bool:
	"""False when the user is an agent user and none of its own roles gives `ptype` on `doc`."""
	user = user or frappe.session.user
	if not agent_of(user):
		return True

	ptype = ptype or "read"
	is_owner = (doc.get("owner") or "").lower() == user.lower()
	if not _gives(_own_rows(doc.doctype, user), ptype, is_owner):
		return False

	person = run_person(user)
	if person and ptype in READS:
		return bool(frappe.has_permission(doc.doctype, ptype, doc, user=person))
	if person and ptype in REVEALS:
		return bool(frappe.has_permission(doc.doctype, "read", doc, user=person))

	return True


def permission_query_conditions(user=None, doctype=None) -> str:
	"""For an agent user: no row when its own roles may not read `doctype`, only its own records when they may read
	only those. Nothing for any other user."""
	user = user or frappe.session.user
	if not agent_of(user) or not doctype:
		return ""

	person = run_person(user)

	if frappe.get_meta(doctype).istable:
		parents = [
			parent
			for parent in _parents(doctype)
			if _reads(_own_rows(parent, user), is_owner=False)
			and (not person or _person_role_reads(parent, person))
		]
		if not parents:
			return NO_ROW
		if not person:
			return f"`tab{doctype}`.`parenttype` in ({', '.join(frappe.db.escape(parent) for parent in parents)})"
		return " or ".join(_child_rows(doctype, parent, person) for parent in parents).join("()")

	own = _own_condition(doctype, user)
	if not person or own == NO_ROW:
		return own

	theirs = _person_condition(doctype, person)
	if theirs == NO_ROW or not own:
		return theirs

	return f"({own}) and ({theirs})" if theirs else own


def _own_condition(doctype: str, user: str) -> str:
	rows = _own_rows(doctype, user)
	if _reads(rows, is_owner=False):
		return ""

	if _reads(rows, is_owner=True):
		return f"`tab{doctype}`.`owner` = {frappe.db.escape(user)}"

	return NO_ROW


def _person_condition(doctype: str, person: str) -> str:
	"""The rows of `doctype` the person may list: with a role that reads it, their owner rules, User Permissions and
	other apps' hooks; with none, only the records shared with them."""
	if _person_role_reads(doctype, person):
		return build_match_conditions(doctype, user=person)

	shared = share.get_shared(doctype, person)
	if not shared:
		return NO_ROW

	return f"`tab{doctype}`.`name` in ({', '.join(frappe.db.escape(name) for name in shared)})"


def _child_rows(child: str, parent: str, person: str) -> str:
	"""The rows of `child` under the records of `parent` the person may list: their owner rules, User Permissions and
	other apps' hooks."""
	rows = f"`tab{child}`.`parenttype` = {frappe.db.escape(parent)}"
	theirs = build_match_conditions(parent, user=person)
	if not theirs:
		return rows
	return f"({rows} and `tab{child}`.`parent` in (select `name` from `tab{parent}` where {theirs}))"


def _person_role_reads(doctype: str, person: str) -> bool:
	return bool(get_role_permissions(doctype, user=person).get("read"))


def install() -> None:
	"""Makes the framework's `frappe.share.get_shared`, which every share check calls, find no share for an agent user.
	Safe to call again."""
	original = share.get_shared
	if getattr(original, _MARK, False):
		return

	@functools.wraps(original)
	def get_shared(doctype, user=None, *args, **kwargs):
		if agent_of(user or frappe.session.user):
			return []
		return original(doctype, user, *args, **kwargs)

	setattr(get_shared, _MARK, True)
	share.get_shared = get_shared


def _own_rows(doctype: str, user: str) -> list:
	found = getattr(frappe.local, REQUEST_KEY, None)
	if found is None:
		found = {}
		setattr(frappe.local, REQUEST_KEY, found)

	if (doctype, user) not in found:
		own = set(get_roles(user, with_standard=False))
		found[doctype, user] = [
			row for row in frappe.get_meta(doctype).permissions if row.role in own and not cint(row.permlevel)
		]

	return found[doctype, user]


def _parents(child: str) -> list:
	found = getattr(frappe.local, PARENTS_KEY, None)
	if found is None:
		found = {}
		setattr(frappe.local, PARENTS_KEY, found)

	if child not in found:
		table = {"fieldtype": ["in", TABLE_FIELDS], "options": child}
		found[child] = sorted(
			set(frappe.get_all("DocField", filters=table, pluck="parent"))
			| set(frappe.get_all("Custom Field", filters=table, pluck="dt"))
		)

	return found[child]


def _reads(rows: list, is_owner: bool) -> bool:
	return _gives(rows, "read", is_owner) or _gives(rows, "select", is_owner)


def _gives(rows: list, ptype: str, is_owner: bool) -> bool:
	return any(row.get(ptype) and (not row.get("if_owner") or is_owner or ptype == "create") for row in rows)

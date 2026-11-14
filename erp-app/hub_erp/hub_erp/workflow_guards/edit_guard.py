# License: MIT
"""Enforce Only Allow Edit For on the server: the `doc_events` "*" `before_validate` hook.

A Workflow state's "Only Allow Edit For" makes the form read-only for other users, but Frappe's server does not read
it, so the REST API can change a record while it waits for someone else's approval. When the record's active Workflow
has "Enforce Only Allow Edit For on the server" ticked, a user who holds no editor role of the saved state may change
only the state, the Update Field of the state they move it to, and the docstatus of a Submit: what the Workflow's own
buttons change. A row added, removed or changed, or any other field, is refused. Frappe still checks that the move is
one of their transitions.

It runs at `before_validate`, before ERPNext works out totals and taxes, so only what the user sent is compared. A value
that only moves between an empty string and None (as `fetch_from` does on save) is not a change. A new record and code
that saves with `ignore_permissions` are not checked. `access/agent/edit_guard.py` keeps its
own stricter rule for the AI agent on every Workflow.
"""

import frappe
from frappe import _
from frappe.core.doctype.version.version import get_diff
from frappe.model.workflow import get_workflow

from hub_erp.workflow_guards.custom_fields import ENFORCE_ALLOW_EDIT


def refuse_edit_outside_allow_edit(doc, method=None) -> None:
	if doc.is_new() or doc.flags.ignore_permissions or not doc.meta.get_workflow():
		return

	workflow = get_workflow(doc.doctype)
	before = doc.get_doc_before_save()
	if not workflow.get(ENFORCE_ALLOW_EDIT) or not before:
		return

	field = workflow.workflow_state_field
	saved = before.get(field) or workflow.states[0].state
	editors = {row.allow_edit for row in workflow.states if row.state == saved}
	if editors & set(frappe.get_roles()):
		return

	# `docstatus` changes on a Submit; whether this user may submit is Frappe's Submit right and `submit_guard.py`.
	allowed = {field, "docstatus"} | {
		row.update_field for row in workflow.states if row.state == doc.get(field) and row.update_field
	}
	if _changes_outside(get_diff(before, doc), allowed):
		frappe.throw(
			_("{0} is {1}: you may not change it now. Only {2} may edit it in this state.").format(
				doc.name, frappe.bold(saved), ", ".join(sorted(editors))
			),
			frappe.PermissionError,
		)


def _changes_outside(diff, allowed: set[str]) -> bool:
	if not diff:
		return False
	if diff.added or diff.removed:
		return True

	# fetch_from turns a line's '' into None on save; that is not something the person changed.
	if any(_has_real_change(changes) for _fieldname, _idx, _name, changes in diff.row_changed):
		return True
	return any(
		fieldname not in allowed
		for fieldname, old, new in diff.changed
		if not (_is_blank(old) and _is_blank(new))
	)


def _has_real_change(changes) -> bool:
	return any(not (_is_blank(old) and _is_blank(new)) for _fieldname, old, new in changes)


def _is_blank(value) -> bool:
	return value is None or value == ""

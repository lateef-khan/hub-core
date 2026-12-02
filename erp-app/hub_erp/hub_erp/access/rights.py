# License: MIT
"""One way to write what a role may do: its Custom DocPerm rows, made the way Role Permissions Manager makes them
(`frappe.permissions.add_permission`).

There are three kinds of write, and each caller keeps the one it had:

- `set_rights`: the role's row on one DocType and level holds exactly the given rights; every other right is off.
- `keep_only`: the role has rows on one DocType only, one for each level, each with exactly its rights. Every other
  row of the role is deleted.
- `grant`: adds rights to the role's row and takes none away. A new row keeps the rights the framework gives it.
"""

from collections.abc import Iterable, Mapping

import frappe
from frappe.permissions import add_permission

# Every right of a permission row. The framework's own `frappe.permissions.rights` leaves out `mask`, `impersonate` and
# `if_owner`, so an exact write with it would not reset those.
ALL_RIGHTS = (
	"select",
	"read",
	"write",
	"create",
	"delete",
	"submit",
	"cancel",
	"amend",
	"mask",
	"report",
	"export",
	"import",
	"share",
	"print",
	"email",
	"impersonate",
	"if_owner",
)


def exact(rights: Mapping[str, int]) -> dict[str, int]:
	"""Every right of a permission row, on or off: `rights` as given, every other right off."""
	return dict.fromkeys(ALL_RIGHTS, 0) | dict(rights)


def set_rights(doctype: str, role: str, permlevel: int, rights: Mapping[str, int]) -> bool:
	"""Makes the role's row on `doctype` at `permlevel` when there is none, and gives it exactly `rights`. Returns
	whether it changed the row. A change made by hand to the row does not last."""
	perm = _row(doctype, role, permlevel)
	if not _set_exact(perm, rights):
		return False

	frappe.clear_cache(doctype=doctype)
	return True


def keep_only(doctype: str, role: str, rights_by_level: Mapping[int, Mapping[str, int]]) -> None:
	"""Gives the role one row on `doctype` for each level of `rights_by_level`, each with exactly its rights, and
	deletes every other row of the role. A row that is there already, made by hand or by an earlier run, is kept."""
	for permlevel in rights_by_level:
		if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": permlevel}):
			add_permission(doctype, role, permlevel)

	for name in frappe.get_all("Custom DocPerm", filters={"role": role}, pluck="name"):
		perm = frappe.get_doc("Custom DocPerm", name)
		if perm.parent != doctype or perm.permlevel not in rights_by_level:
			# Not perm.delete(): DocPerm has a field called delete.
			frappe.delete_doc("Custom DocPerm", name)
			continue

		_set_exact(perm, rights_by_level[perm.permlevel])

	frappe.clear_cache(doctype=doctype)


def grant(doctype: str, role: str, permlevel: int, rights: Iterable[str]) -> None:
	"""Adds `rights` to the role's row on `doctype` at `permlevel`, making the row when there is none. Takes no right
	away."""
	perm = _row(doctype, role, permlevel)
	missing = {right: 1 for right in rights if not perm.get(right)}
	if missing:
		perm.update(missing)
		perm.save()

	frappe.clear_cache(doctype=doctype)


def _row(doctype: str, role: str, permlevel: int):
	row = {"parent": doctype, "role": role, "permlevel": permlevel, "if_owner": 0}
	if not frappe.db.exists("Custom DocPerm", row):
		add_permission(doctype, role, permlevel)

	return frappe.get_doc("Custom DocPerm", row)


def _set_exact(perm, rights: Mapping[str, int]) -> bool:
	wanted = exact(rights)
	if all(perm.get(right) == value for right, value in wanted.items()):
		return False

	perm.update(wanted)
	perm.save()
	return True

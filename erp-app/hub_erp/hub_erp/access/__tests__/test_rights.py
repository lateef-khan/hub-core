# License: MIT

from unittest import mock

import pytest

from hub_erp.access import rights

LEVELS = {0: {"read": 1, "write": 1, "create": 1}, 1: {"read": 1}}


def test_an_exact_row_names_every_right_and_turns_off_the_ones_not_given():
	# The rights of a DocPerm row in the framework version 16 (frappe/core/doctype/docperm/docperm.json).
	every_right = {
		"select", "read", "write", "create", "delete", "submit", "cancel", "amend",
		"mask", "report", "export", "import", "share", "print", "email", "impersonate", "if_owner",
	}  # fmt: skip
	row = rights.exact({"read": 1})
	assert set(row) == every_right
	assert {right for right, on in row.items() if on} == {"read"}


def _row(parent, permlevel):
	"""A Custom DocPerm. (Mock's own `parent` argument would eat the keyword, so set it after.)"""
	row = mock.MagicMock()
	row.parent = parent
	row.permlevel = permlevel
	return row


@pytest.fixture
def site():
	with (
		mock.patch.object(rights, "frappe") as frappe,
		mock.patch.object(rights, "add_permission") as add_permission,
	):
		frappe.db.exists.return_value = True
		frappe.get_all.return_value = []
		yield frappe, add_permission


def _rows(frappe, rows):
	"""Make Custom DocPerm lookups return `rows`, a dict of row name to row."""
	frappe.get_all.return_value = list(rows)
	frappe.get_doc.side_effect = lambda doctype, name=None: rows[name]


def test_keep_only_makes_a_row_for_each_missing_level(site):
	frappe, add_permission = site
	frappe.db.exists.return_value = False
	rights.keep_only("User", "Hub User Manager", LEVELS)
	assert add_permission.call_args_list == [
		mock.call("User", "Hub User Manager", 0),
		mock.call("User", "Hub User Manager", 1),
	]


def test_keep_only_does_not_make_again_a_level_1_row_added_by_hand(site):
	frappe, add_permission = site
	# The level 1 row is there; the level 0 row is not.
	frappe.db.exists.side_effect = lambda doctype, filters=None: filters["permlevel"] == 1
	rights.keep_only("User", "Hub User Manager", LEVELS)
	add_permission.assert_called_once_with("User", "Hub User Manager", 0)


@pytest.mark.parametrize(("parent", "permlevel"), [("Item", 0), ("Item", 1), ("User", 2)])
def test_keep_only_deletes_a_row_on_anything_but_its_doctype_and_levels(site, parent, permlevel):
	frappe, _ = site
	_rows(frappe, {"row-1": _row(parent, permlevel)})
	rights.keep_only("User", "Hub User Manager", LEVELS)
	frappe.delete_doc.assert_called_once_with("Custom DocPerm", "row-1")


@pytest.mark.parametrize(("permlevel", "on"), [(0, {"read", "write", "create"}), (1, {"read"})])
def test_keep_only_sets_again_a_right_changed_by_hand(site, permlevel, on):
	frappe, _ = site
	row = _row("User", permlevel)
	row.get.side_effect = lambda right: 1  # every right on, including delete
	_rows(frappe, {"row-1": row})
	rights.keep_only("User", "Hub User Manager", LEVELS)
	(written,) = row.update.call_args.args
	assert {right for right, value in written.items() if value} == on
	assert len(written) == 17  # every right of a framework version 16 DocPerm row, the ones off too
	row.save.assert_called_once_with()


def test_keep_only_leaves_alone_a_row_that_is_right(site):
	frappe, _ = site
	row = _row("User", 1)
	row.get.side_effect = lambda right: 1 if right == "read" else 0
	_rows(frappe, {"row-1": row})
	rights.keep_only("User", "Hub User Manager", LEVELS)
	row.save.assert_not_called()
	frappe.delete_doc.assert_not_called()

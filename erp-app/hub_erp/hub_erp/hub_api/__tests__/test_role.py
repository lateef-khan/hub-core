# License: MIT

from unittest import mock

import pytest

from hub_erp.hub_api import role
from hub_erp.hub_api.rights import wanted_rights


def _row(parent, permlevel):
	"""A Custom DocPerm. (Mock's own `parent` argument would eat the keyword, so set it after.)"""
	row = mock.MagicMock()
	row.parent = parent
	row.permlevel = permlevel
	return row


@pytest.fixture
def site():
	with (
		mock.patch.object(role, "frappe") as frappe,
		mock.patch.object(role, "add_permission") as add_permission,
	):
		frappe.db.exists.return_value = True
		frappe.get_doc.return_value = mock.MagicMock(desk_access=0, disabled=0)
		frappe.get_all.return_value = []
		yield frappe, add_permission


def test_a_role_that_is_right_is_left_alone(site):
	frappe, add_permission = site
	role.ensure_role()
	frappe.get_doc.return_value.save.assert_not_called()
	add_permission.assert_not_called()


def test_a_missing_role_is_made_without_desk_access_and_gets_its_permission_rows(site):
	frappe, add_permission = site
	frappe.db.exists.return_value = False
	role.ensure_role()
	frappe.get_doc.assert_any_call({"doctype": "Role", "role_name": "Hub User Manager", "desk_access": 0})
	assert add_permission.call_args_list == [
		mock.call("User", "Hub User Manager", 0),
		mock.call("User", "Hub User Manager", 1),
	]


def test_a_level_1_row_added_by_hand_is_not_made_again(site):
	frappe, add_permission = site
	# The role and the level 1 row are there; the level 0 row is not.
	frappe.db.exists.side_effect = lambda doctype, filters=None: (
		doctype == "Role" or filters["permlevel"] == 1
	)
	role.ensure_role()
	add_permission.assert_called_once_with("User", "Hub User Manager", 0)


def test_a_role_given_desk_access_by_hand_loses_it(site):
	frappe, _ = site
	doc = frappe.get_doc.return_value
	doc.desk_access = 1
	role.ensure_role()
	assert doc.desk_access == 0
	doc.save.assert_called_once_with()


def _rows(frappe, rows):
	"""Make Custom DocPerm lookups return `rows`, a dict of row name to row."""
	frappe.get_all.return_value = list(rows)
	frappe.get_doc.side_effect = lambda doctype, name=None: (
		rows[name] if doctype == "Custom DocPerm" else mock.MagicMock(desk_access=0, disabled=0)
	)


@pytest.mark.parametrize(("parent", "permlevel"), [("Item", 0), ("Item", 1), ("User", 2)])
def test_a_permission_row_on_anything_but_user_levels_0_and_1_is_deleted(site, parent, permlevel):
	frappe, _ = site
	_rows(frappe, {"row-1": _row(parent, permlevel)})
	role.ensure_role()
	frappe.delete_doc.assert_called_once_with("Custom DocPerm", "row-1")


@pytest.mark.parametrize("permlevel", [0, 1])
def test_a_permission_row_with_a_right_changed_by_hand_is_set_again(site, permlevel):
	frappe, _ = site
	row = _row("User", permlevel)
	row.get.side_effect = lambda right: 1  # every right on, including delete
	_rows(frappe, {"row-1": row})
	role.ensure_role()
	row.update.assert_called_once_with(wanted_rights(permlevel))
	row.save.assert_called_once_with()


def test_the_level_1_row_that_is_read_only_is_left_alone(site):
	frappe, _ = site
	row = _row("User", 1)
	row.get.side_effect = lambda right: 1 if right == "read" else 0
	_rows(frappe, {"row-1": row})
	role.ensure_role()
	row.save.assert_not_called()
	frappe.delete_doc.assert_not_called()

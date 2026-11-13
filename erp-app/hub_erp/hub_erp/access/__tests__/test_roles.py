# License: MIT

from unittest import mock

import pytest

from hub_erp.access import roles


@pytest.fixture
def site():
	"""A site where the role is there, enabled, with no desk access."""
	role = mock.MagicMock(desk_access=0, disabled=0)
	with mock.patch.object(roles, "frappe") as frappe:
		frappe.db.exists.return_value = True
		frappe.get_doc.side_effect = lambda *args: (
			role if args == ("Role", "Hub User Manager") else mock.MagicMock()
		)
		yield frappe, role


def test_a_role_that_is_right_is_left_alone(site):
	_, role = site
	assert roles.ensure_own_role("Hub User Manager", desk_access=False) is False
	role.save.assert_not_called()


@pytest.mark.parametrize("desk_access", [False, True])
def test_a_missing_role_is_made_with_the_desk_access_it_needs(site, desk_access):
	frappe, role = site
	frappe.db.exists.return_value = False
	role.desk_access = int(desk_access)
	assert roles.ensure_own_role("Hub User Manager", desk_access) is True
	frappe.get_doc.assert_any_call(
		{"doctype": "Role", "role_name": "Hub User Manager", "desk_access": int(desk_access)}
	)


def test_a_role_given_desk_access_by_hand_loses_it(site):
	_, role = site
	role.desk_access = 1
	assert roles.ensure_own_role("Hub User Manager", desk_access=False) is True
	assert role.desk_access == 0
	role.save.assert_called_once_with()


def test_a_role_that_lost_desk_access_or_was_disabled_is_put_right(site):
	_, role = site
	role.disabled = 1
	assert roles.ensure_own_role("Hub User Manager", desk_access=True) is True
	assert (role.desk_access, role.disabled) == (1, 0)
	role.save.assert_called_once_with()

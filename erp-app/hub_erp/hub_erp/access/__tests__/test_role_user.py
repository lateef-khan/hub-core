# License: MIT

from unittest import mock

import pytest

from hub_erp.access import role_user

USER = "hub-api@erp.invalid"
ROLE = "Hub User Manager"


@pytest.fixture
def site():
	user = mock.MagicMock(enabled=1)
	user.roles = [mock.Mock(role=ROLE)]
	with mock.patch.object(role_user, "frappe") as frappe:
		frappe.db.exists.return_value = True
		frappe.get_doc.return_value = user
		yield frappe, user


def test_a_user_that_is_right_is_left_alone(site):
	_, user = site
	assert role_user.ensure_role_user(USER, "Hub", ROLE) is False
	user.save.assert_not_called()


def test_a_user_who_does_not_exist_is_made_with_the_one_role_and_no_welcome_mail(site):
	frappe, _ = site
	frappe.db.exists.return_value = False
	assert role_user.ensure_role_user(USER, "Hub", ROLE) is True
	frappe.get_doc.assert_any_call(
		{
			"doctype": "User",
			"email": USER,
			"first_name": "Hub",
			"send_welcome_email": 0,
			"roles": [{"role": ROLE}],
		}
	)


def test_a_disabled_user_or_one_with_other_roles_is_put_right(site):
	_, user = site
	user.enabled = 0
	user.roles = [mock.Mock(role=ROLE), mock.Mock(role="System Manager")]
	assert role_user.ensure_role_user(USER, "Hub", ROLE) is True
	user.set.assert_called_once_with("roles", [{"role": ROLE}])
	assert user.enabled == 1
	user.save.assert_called_once_with()

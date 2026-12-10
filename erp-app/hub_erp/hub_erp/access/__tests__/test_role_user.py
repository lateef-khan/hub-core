from unittest import mock

import pytest

from hub_erp.access import role_user
from hub_erp.hub_api.types.api_pair import ApiPair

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


@pytest.fixture
def keyed(site):
	frappe, user = site
	user.api_key = "old-key"
	frappe.generate_hash.side_effect = ["new-key", "new-secret"]
	with mock.patch.object(role_user, "get_decrypted_password", return_value="old-secret"):
		yield user


def test_the_pair_in_secrets_that_is_the_users_stays_and_nothing_is_saved(keyed):
	assert role_user.new_pair_unless_known(USER, ApiPair("old-key", "old-secret")) is None
	keyed.save.assert_not_called()


@pytest.mark.parametrize("known", [None, ApiPair("old-key", "wrong"), ApiPair("wrong", "old-secret")])
def test_a_pair_that_is_not_the_users_is_replaced(keyed, known):
	assert role_user.new_pair_unless_known(USER, known) == ApiPair("new-key", "new-secret")
	assert (keyed.api_key, keyed.api_secret) == ("new-key", "new-secret")
	keyed.save.assert_called_once_with()

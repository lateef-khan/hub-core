# License: MIT

from unittest import mock

import pytest

from hub_erp.hub_api import hub_api_user
from hub_erp.hub_api.types.api_pair import ApiPair

USER = "hub-api@erp.invalid"
ROLE = "Hub User Manager"


def test_a_pair_in_secrets_is_known_only_when_it_has_both_halves():
	assert hub_api_user.load_known_pair({"HUB_API_KEY": "k", "HUB_API_SECRET": "s"}) == ApiPair("k", "s")
	assert hub_api_user.load_known_pair({"HUB_API_KEY": "k"}) is None
	assert hub_api_user.load_known_pair({"HUB_API_KEY": "", "HUB_API_SECRET": ""}) is None
	assert hub_api_user.load_known_pair({}) is None


@pytest.fixture
def site():
	user = mock.MagicMock(api_key="old-key", enabled=1)
	user.roles = [mock.Mock(role=ROLE)]
	with (
		mock.patch.object(hub_api_user, "frappe") as frappe,
		mock.patch.object(hub_api_user, "ensure_role") as ensure_role,
		mock.patch.object(hub_api_user, "get_decrypted_password") as password,
	):
		frappe.db.exists.return_value = True
		frappe.get_doc.return_value = user
		frappe.generate_hash.side_effect = ["new-key", "new-secret"]
		password.return_value = "old-secret"
		yield frappe, user, ensure_role


def test_the_pair_in_secrets_that_is_the_users_stays_and_nothing_is_saved(site):
	_, user, ensure_role = site
	assert hub_api_user.ensure_hub_api_user(ApiPair("old-key", "old-secret")) is None
	ensure_role.assert_called_once_with()
	user.save.assert_not_called()


@pytest.mark.parametrize("known", [None, ApiPair("old-key", "wrong"), ApiPair("wrong", "old-secret")])
def test_a_pair_that_is_not_the_users_is_replaced(site, known):
	_, user, _ = site
	assert hub_api_user.ensure_hub_api_user(known) == ApiPair("new-key", "new-secret")
	assert (user.api_key, user.api_secret) == ("new-key", "new-secret")
	user.save.assert_called_once_with()


def test_a_user_who_does_not_exist_is_made_with_the_one_role_and_no_welcome_mail(site):
	frappe, _, _ = site
	frappe.db.exists.return_value = False
	hub_api_user.ensure_hub_api_user(None)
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
	_, user, _ = site
	user.enabled = 0
	user.roles = [mock.Mock(role=ROLE), mock.Mock(role="System Manager")]
	hub_api_user.ensure_hub_api_user(ApiPair("old-key", "old-secret"))
	user.set.assert_called_once_with("roles", [{"role": ROLE}])
	assert user.enabled == 1
	user.save.assert_called_once_with()

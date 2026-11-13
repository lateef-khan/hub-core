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
	user = mock.MagicMock(api_key="old-key")
	with (
		mock.patch.object(hub_api_user, "frappe") as frappe,
		mock.patch.object(hub_api_user, "ensure_hub_api_role") as ensure_role,
		mock.patch.object(hub_api_user, "ensure_role_user") as ensure_user,
		mock.patch.object(hub_api_user, "get_decrypted_password") as password,
	):
		frappe.get_doc.return_value = user
		frappe.generate_hash.side_effect = ["new-key", "new-secret"]
		password.return_value = "old-secret"
		yield user, ensure_role, ensure_user


def test_the_pair_in_secrets_that_is_the_users_stays_and_nothing_is_saved(site):
	user, ensure_role, ensure_user = site
	assert hub_api_user.ensure_hub_api_user(ApiPair("old-key", "old-secret")) is None
	ensure_role.assert_called_once_with()
	ensure_user.assert_called_once_with(USER, "Hub", ROLE)
	user.save.assert_not_called()


@pytest.mark.parametrize("known", [None, ApiPair("old-key", "wrong"), ApiPair("wrong", "old-secret")])
def test_a_pair_that_is_not_the_users_is_replaced(site, known):
	user, _, _ = site
	assert hub_api_user.ensure_hub_api_user(known) == ApiPair("new-key", "new-secret")
	assert (user.api_key, user.api_secret) == ("new-key", "new-secret")
	user.save.assert_called_once_with()

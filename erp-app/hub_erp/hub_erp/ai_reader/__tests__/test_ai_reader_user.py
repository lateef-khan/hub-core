# License: MIT

from unittest import mock

import pytest

from hub_erp.ai_reader import ai_reader_user
from hub_erp.hub_api.types.api_pair import ApiPair

USER = "hub-ai@erp.invalid"
ROLE = "Hub AI Reader"


def test_the_pair_in_secrets_is_read_from_the_token_line():
	assert ai_reader_user.load_known_pair({"AI_READER_AUTH": "token k:s"}) == ApiPair("k", "s")


@pytest.mark.parametrize(
	"environ",
	[
		{},
		{"AI_READER_AUTH": ""},
		{"AI_READER_AUTH": "token k:"},
		{"AI_READER_AUTH": "token :s"},
		{"AI_READER_AUTH": "k:s"},
	],
)
def test_a_line_that_is_not_a_whole_token_pair_is_no_known_pair(environ):
	assert ai_reader_user.load_known_pair(environ) is None


@pytest.fixture
def site():
	user = mock.MagicMock(api_key="old-key")
	with (
		mock.patch.object(ai_reader_user, "frappe") as frappe,
		mock.patch.object(ai_reader_user, "ensure_ai_reader_role") as ensure_role,
		mock.patch.object(ai_reader_user, "ensure_role_user") as ensure_user,
		mock.patch.object(ai_reader_user, "get_decrypted_password") as password,
	):
		frappe.get_doc.return_value = user
		frappe.generate_hash.side_effect = ["new-key", "new-secret"]
		password.return_value = "old-secret"
		yield user, ensure_role, ensure_user


def test_the_pair_in_secrets_that_is_the_users_stays_and_nothing_is_saved(site):
	user, ensure_role, ensure_user = site
	assert ai_reader_user.ensure_ai_reader_user(ApiPair("old-key", "old-secret")) is None
	ensure_role.assert_called_once_with()
	ensure_user.assert_called_once_with(USER, "Hub AI", ROLE)
	user.save.assert_not_called()


@pytest.mark.parametrize("known", [None, ApiPair("old-key", "wrong"), ApiPair("wrong", "old-secret")])
def test_a_pair_that_is_not_the_users_is_replaced(site, known):
	user, _, _ = site
	assert ai_reader_user.ensure_ai_reader_user(known) == ApiPair("new-key", "new-secret")
	assert (user.api_key, user.api_secret) == ("new-key", "new-secret")
	user.save.assert_called_once_with()

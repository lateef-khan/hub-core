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
	user = mock.MagicMock(api_key="old-key", enabled=1)
	user.roles = [mock.Mock(role=ROLE)]
	role = mock.MagicMock(desk_access=1, disabled=0)

	def get_doc(*args):
		return role if args == ("Role", ROLE) else user

	with (
		mock.patch.object(ai_reader_user, "frappe") as frappe,
		mock.patch.object(ai_reader_user, "get_decrypted_password") as password,
	):
		frappe.db.exists.return_value = True
		frappe.get_doc.side_effect = get_doc
		frappe.generate_hash.side_effect = ["new-key", "new-secret"]
		password.return_value = "old-secret"
		yield frappe, user, role


def test_the_pair_in_secrets_that_is_the_users_stays_and_nothing_is_saved(site):
	_, user, role = site
	assert ai_reader_user.ensure_ai_reader_user(ApiPair("old-key", "old-secret")) is None
	user.save.assert_not_called()
	role.save.assert_not_called()


@pytest.mark.parametrize("known", [None, ApiPair("old-key", "wrong"), ApiPair("wrong", "old-secret")])
def test_a_pair_that_is_not_the_users_is_replaced(site, known):
	_, user, _ = site
	assert ai_reader_user.ensure_ai_reader_user(known) == ApiPair("new-key", "new-secret")
	assert (user.api_key, user.api_secret) == ("new-key", "new-secret")
	user.save.assert_called_once_with()


def test_a_role_that_does_not_exist_is_made_with_desk_access_and_no_permission_rows(site):
	frappe, _, _ = site
	frappe.db.exists.side_effect = lambda doctype, *_: doctype != "Role"
	ai_reader_user.ensure_ai_reader_user(None)
	frappe.get_doc.assert_any_call({"doctype": "Role", "role_name": ROLE, "desk_access": 1})


def test_a_role_that_lost_desk_access_or_was_disabled_is_put_right(site):
	_, _, role = site
	role.desk_access = 0
	role.disabled = 1
	ai_reader_user.ensure_ai_reader_user(ApiPair("old-key", "old-secret"))
	assert (role.desk_access, role.disabled) == (1, 0)
	role.save.assert_called_once_with()


def test_a_user_who_does_not_exist_is_made_with_the_one_role_and_no_welcome_mail(site):
	frappe, _, _ = site
	frappe.db.exists.side_effect = lambda doctype, *_: doctype != "User"
	ai_reader_user.ensure_ai_reader_user(None)
	frappe.get_doc.assert_any_call(
		{
			"doctype": "User",
			"email": USER,
			"first_name": "Hub AI",
			"send_welcome_email": 0,
			"roles": [{"role": ROLE}],
		}
	)


def test_a_disabled_user_or_one_with_other_roles_is_put_right(site):
	_, user, _ = site
	user.enabled = 0
	user.roles = [mock.Mock(role=ROLE), mock.Mock(role="System Manager")]
	ai_reader_user.ensure_ai_reader_user(ApiPair("old-key", "old-secret"))
	user.set.assert_called_once_with("roles", [{"role": ROLE}])
	assert user.enabled == 1
	user.save.assert_called_once_with()

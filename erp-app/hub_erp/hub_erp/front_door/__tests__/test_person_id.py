# License: MIT

import uuid
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.front_door import person_id as person_id_module
from hub_erp.front_door.person_id import give_person_id

FRAPPE_HASH = "a" * 39


def _user(name: str, person_id: str | None = None) -> mock.Mock:
	user = mock.Mock()
	user.name = name
	user.get_social_login_userid.return_value = person_id
	return user


def test_a_user_without_a_person_id_gets_a_uuid():
	user = _user("ana@example.com")
	give_person_id(user)
	provider, person_id = user.set_social_login_userid.call_args.args
	assert provider == "frappe"
	assert str(uuid.UUID(person_id)) == person_id


def test_a_user_who_has_a_person_id_keeps_it():
	user = _user("ana@example.com", person_id="6b0a6d2e-0000-4000-8000-000000000001")
	give_person_id(user)
	user.set_social_login_userid.assert_not_called()


def test_a_user_whose_row_holds_frappes_hash_gets_a_uuid_in_its_place():
	user = _user("ana@example.com", person_id=FRAPPE_HASH)
	give_person_id(user)
	provider, person_id = user.set_social_login_userid.call_args.args
	assert provider == "frappe"
	assert str(uuid.UUID(person_id)) == person_id


@pytest.mark.parametrize("name", ["Administrator", "Guest"])
def test_administrator_and_guest_get_none(name):
	user = _user(name)
	give_person_id(user)
	user.set_social_login_userid.assert_not_called()


def test_two_new_users_get_different_ids():
	first, second = _user("a@example.com"), _user("b@example.com")
	give_person_id(first)
	give_person_id(second)
	assert first.set_social_login_userid.call_args != second.set_social_login_userid.call_args


def _rows(*rows):
	return [SimpleNamespace(name=f"row-{parent}", parent=parent, userid=userid) for parent, userid in rows]


def test_every_user_whose_row_holds_a_hash_gets_a_uuid_and_a_uuid_row_is_left_alone():
	kept = "6b0a6d2e-0000-4000-8000-000000000001"
	with mock.patch.object(person_id_module, "frappe") as frappe:
		frappe.get_all.return_value = _rows(("bo@example.com", FRAPPE_HASH), ("ana@example.com", kept))

		changed = person_id_module.give_every_user_a_person_id()

	assert changed == ["bo@example.com"]
	((doctype, row, field, value),) = [call.args for call in frappe.db.set_value.call_args_list]
	assert (doctype, row, field) == ("User Social Login", "row-bo@example.com", "userid")
	assert str(uuid.UUID(value)) == value
	assert frappe.get_all.call_args.kwargs["filters"]["parent"] == ["not in", ("Administrator", "Guest")]


def test_every_user_already_holding_a_uuid_changes_nothing():
	with mock.patch.object(person_id_module, "frappe") as frappe:
		frappe.get_all.return_value = _rows(("ana@example.com", "6b0a6d2e-0000-4000-8000-000000000001"))

		assert person_id_module.give_every_user_a_person_id() == []

	frappe.db.set_value.assert_not_called()

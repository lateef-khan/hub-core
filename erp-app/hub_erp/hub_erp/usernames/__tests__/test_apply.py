# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.usernames import apply


def new_user(first_name="Tim", last_name="", username=None, name="tim@example.com", is_new=True):
	user = mock.Mock()
	user.is_new.return_value = is_new
	user.first_name, user.last_name, user.username, user.name = first_name, last_name, username, name
	return user


def row(name, first_name, last_name="", username=None):
	return SimpleNamespace(name=name, first_name=first_name, last_name=last_name, username=username)


@pytest.fixture(autouse=True)
def rule():
	"""The company app turns the rule on (`hub_erp_first_name_usernames = True`)."""
	with mock.patch.object(apply, "hook_flag", return_value=True) as hook_flag:
		yield hook_flag


@pytest.fixture
def site():
	with mock.patch.object(apply, "frappe") as frappe:
		frappe.get_all.return_value = []
		yield frappe


def test_a_new_user_gets_their_first_name_as_username(site):
	user = new_user("Alan", "Rice")
	apply.give_username(user)
	assert user.username == "alan"


def test_with_the_rule_off_a_new_user_is_left_to_frappe(site, rule):
	rule.return_value = False
	user = new_user("Alan", "Rice")
	apply.give_username(user)
	assert user.username is None
	rule.assert_called_once_with("hub_erp_first_name_usernames")


def test_a_new_user_whose_first_name_is_taken_gets_first_name_and_last_initial_and_the_old_user_keeps_theirs(
	site,
):
	site.get_all.return_value = ["tim", "alan"]
	user = new_user("Tim", "Tran")
	apply.give_username(user)
	assert user.username == "timt"


def test_a_username_typed_by_hand_is_kept(site):
	user = new_user("Alan", "Rice", username="arice")
	apply.give_username(user)
	assert user.username == "arice"


def test_an_existing_user_is_not_renamed_on_save(site):
	user = new_user("Alan", "Rice", is_new=False)
	apply.give_username(user)
	assert user.username is None


def test_a_new_user_whose_whole_name_is_in_first_name_is_named_by_the_first_word(site):
	site.get_all.return_value = ["alan"]
	user = new_user("Alan Rice", "")
	apply.give_username(user)
	assert user.username == "alanr"


@pytest.mark.parametrize("name", ["Administrator", "Guest", "hub-api@erp.invalid"])
def test_administrator_guest_and_the_hub_api_user_are_left_alone(site, name):
	user = new_user("Hub", "API", name=name)
	apply.give_username(user)
	assert user.username is None


def test_a_new_user_with_no_letters_in_the_name_is_left_to_frappe(site):
	user = new_user("123", "")
	apply.give_username(user)
	assert user.username is None


def test_fixing_existing_users_skips_administrator_guest_and_the_hub_api_user(site):
	apply.apply_to_all_users()
	filters = [call.kwargs["filters"] for call in site.get_all.call_args_list]
	assert filters[0]["name"] == ["not in", ("Administrator", "Guest", "hub-api@erp.invalid")]


def test_fixing_existing_users_gives_every_user_the_rule_and_returns_the_ones_it_changed(site):
	users = [
		row("alan@x.com", "Alan", "Rice", username="alan_rice"),
		row("tw@x.com", "Tim", "Wright", username="tim_wright"),
		row("tt@x.com", "Tim", "Tran", username="timt"),
		row("bo@x.com", "Bo", "Lee", username="bo"),
	]
	site.get_all.side_effect = [users, ["administrator"]]

	changed = apply.apply_to_all_users()

	assert changed == {"alan@x.com": "alan", "tw@x.com": "timw"}


def test_fixing_existing_users_clears_every_changed_username_before_it_sets_any(site):
	users = [
		row("a@x.com", "Tim", "Wright", username="timw_old"),
		row("b@x.com", "Tim", "Tran", username="timw"),
	]
	site.get_all.side_effect = [users, []]

	apply.apply_to_all_users()

	calls = [call.args[1:] for call in site.db.set_value.call_args_list]
	assert calls == [
		("a@x.com", "username", None),
		("b@x.com", "username", None),
		("a@x.com", "username", "timw"),
		("b@x.com", "username", "timt"),
	]


def test_fixing_existing_users_keeps_the_username_of_a_skipped_user(site):
	site.get_all.side_effect = [[row("a@x.com", "Administrator", "Smith")], ["administrator"]]
	assert apply.apply_to_all_users() == {"a@x.com": "administrators"}


def test_fixing_existing_users_keeps_the_username_of_a_user_with_no_letters_in_the_name(site):
	users = [
		row("a@x.com", "123", username="tim"),
		row("tw@x.com", "Tim", "Wright", username="tim_wright"),
	]
	site.get_all.side_effect = [users, []]

	assert apply.apply_to_all_users() == {"tw@x.com": "timw"}


def test_fixing_existing_users_run_twice_changes_nothing_the_second_time(site):
	users = [
		row("tw@x.com", "Tim", "Wright", username="timw"),
		row("tt@x.com", "Tim", "Tran", username="timt"),
	]
	site.get_all.side_effect = [users, []]

	assert apply.apply_to_all_users() == {}
	site.db.set_value.assert_not_called()


def test_a_user_whose_whole_name_is_in_first_name_is_split(site):
	site.get_all.return_value = [
		row("alan@x.com", "Alan Rice"),
		row("ana@x.com", "Ana"),
		row("mary@x.com", "Mary Ann", "Smith"),
	]

	changed = apply.split_existing_names()

	assert changed == ["alan@x.com"]
	site.db.set_value.assert_called_once_with(
		"User", "alan@x.com", {"first_name": "Alan", "last_name": "Rice"}, update_modified=False
	)

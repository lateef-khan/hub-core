# License: MIT

import pytest

from hub_erp.usernames.types.named_user import NamedUser
from hub_erp.usernames.username_rule import (
	letters_only,
	name_parts,
	plan_usernames,
	username_for_new_user,
)


def user(email: str, first: str, last: str = "") -> NamedUser:
	return NamedUser(email, *name_parts(first, last))


@pytest.mark.parametrize(
	("text", "expected"),
	[
		("Alan", "alan"),
		("Jean-Luc", "jeanluc"),
		("José", "jose"),
		("O'Brien", "obrien"),
		("123", ""),
		(None, ""),
	],
)
def test_letters_only_keeps_a_to_z_in_lower_case(text, expected):
	assert letters_only(text) == expected


@pytest.mark.parametrize(
	("first_name", "last_name", "expected"),
	[
		("Tim", "Wright", ("tim", "wright")),
		("Mary Ann", "Smith", ("mary", "smith")),
		("Alan Rice", "", ("alan", "rice")),
		("Alan", "", ("alan", "")),
		("", "", ("", "")),
	],
)
def test_the_first_name_is_the_first_word_and_the_last_name_falls_back_to_the_last_word(
	first_name, last_name, expected
):
	assert name_parts(first_name, last_name) == expected


def test_a_first_name_held_by_one_user_is_the_username():
	plan = plan_usernames([user("alan@x.com", "Alan", "Rice"), user("bo@x.com", "Bo", "Lee")])
	assert plan == {"alan@x.com": "alan", "bo@x.com": "bo"}


def test_users_who_share_a_first_name_each_get_first_name_and_last_initial():
	plan = plan_usernames(
		[user("tw@x.com", "Tim", "Wright"), user("tt@x.com", "Tim", "Tran"), user("bo@x.com", "Bo", "Lee")]
	)
	assert plan == {"tw@x.com": "timw", "tt@x.com": "timt", "bo@x.com": "bo"}


def test_users_who_share_a_first_name_and_a_last_initial_get_the_next_letters():
	plan = plan_usernames([user("a@x.com", "Tim", "Wright"), user("b@x.com", "Tim", "Walsh")])
	assert plan == {"a@x.com": "timw", "b@x.com": "timwa"}


def test_users_with_the_same_whole_name_get_a_number():
	plan = plan_usernames(
		[user("a@x.com", "Tim", "Wu"), user("b@x.com", "Tim", "Wu"), user("c@x.com", "Tim", "Wu")]
	)
	assert plan == {"a@x.com": "timw", "b@x.com": "timwu", "c@x.com": "timwu2"}


def test_a_shared_first_name_where_one_user_has_no_last_name_keeps_the_plain_name_for_that_user():
	plan = plan_usernames([user("a@x.com", "Tim"), user("b@x.com", "Tim", "Wright")])
	assert plan == {"a@x.com": "tim", "b@x.com": "timw"}


def test_two_users_with_no_last_name_and_the_same_first_name_get_a_number():
	plan = plan_usernames([user("a@x.com", "Tim"), user("b@x.com", "Tim")])
	assert plan == {"a@x.com": "tim", "b@x.com": "tim2"}


def test_a_username_of_a_skipped_user_is_never_given_away():
	plan = plan_usernames([user("a@x.com", "Administrator", "Smith")], reserved=["Administrator"])
	assert plan == {"a@x.com": "administrators"}


def test_a_shared_first_names_try_never_takes_the_plain_first_name_of_another_user():
	# Tim W would be `timw`, but a person called Timw already is.
	plan = plan_usernames(
		[user("a@x.com", "Tim", "Wright"), user("b@x.com", "Tim", "Tran"), user("c@x.com", "Timw", "Ng")]
	)
	assert plan["c@x.com"] == "timw"
	assert plan["a@x.com"] == "timwr"
	assert plan["b@x.com"] == "timt"


def test_a_user_with_no_letters_in_the_first_name_gets_no_username():
	assert plan_usernames([user("a@x.com", "123", "Smith")]) == {}


def test_a_later_user_gets_the_plain_first_name_when_it_is_free():
	assert username_for_new_user("tim", "wright", ["alan", "bo"]) == "tim"


def test_a_later_user_whose_first_name_is_taken_gets_first_name_and_last_initial():
	assert username_for_new_user("tim", "wright", ["tim", "alan"]) == "timw"


def test_a_later_user_whose_first_name_and_initial_are_taken_gets_the_next_letters():
	assert username_for_new_user("tim", "wright", ["tim", "timw"]) == "timwr"


def test_a_later_user_with_no_last_name_and_a_taken_first_name_gets_a_number():
	assert username_for_new_user("tim", "", ["tim"]) == "tim2"


def test_taken_names_match_in_any_case():
	assert username_for_new_user("tim", "wright", ["Tim"]) == "timw"

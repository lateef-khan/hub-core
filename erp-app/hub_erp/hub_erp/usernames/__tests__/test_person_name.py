# License: MIT

import pytest

from hub_erp.usernames.person_name import split_full_name


@pytest.mark.parametrize(
	("full_name", "expected"),
	[
		("Alan Rice", ("Alan", "Rice")),
		("Mary Ann Smith", ("Mary Ann", "Smith")),
		("Ana", ("Ana", "")),
		("  Tim   Wright ", ("Tim", "Wright")),
		("", ("", "")),
		(None, ("", "")),
	],
)
def test_the_last_word_is_the_last_name_and_the_rest_is_the_first_name(full_name, expected):
	assert split_full_name(full_name) == expected

# License: MIT

import pytest

from hub_erp.shared.like import like_contains, like_prefix


@pytest.mark.parametrize(
	("typed", "pattern"),
	[("T85", "T85%"), ("50%", "50\\%%"), ("A_1", "A\\_1%"), ("C\\1", "C\\\\1%")],
)
def test_the_start_of_a_value_is_the_text_with_its_wildcards_made_plain(typed, pattern):
	assert like_prefix(typed) == pattern


def test_text_anywhere_in_a_value_is_the_text_made_plain_between_two_wildcards():
	assert like_contains("10%_off") == "%10\\%\\_off%"

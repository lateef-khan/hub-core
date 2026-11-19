# License: MIT

import pytest

from hub_erp.hub_api.types.api_pair import ApiPair


def test_an_authorization_token_line_gives_its_key_and_secret():
	assert ApiPair.from_token_line("token k:s") == ApiPair("k", "s")


@pytest.mark.parametrize("line", ["", "token k:", "token :s", "k:s", "Bearer k:s"])
def test_a_line_that_is_not_a_whole_token_pair_gives_no_pair(line):
	assert ApiPair.from_token_line(line) is None

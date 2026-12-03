# License: MIT
"""What Tracking Settings must hold when it is saved (docs/erp-app/tracking/providers.md, "Keys")."""

import pytest

from hub_erp.shipping.tracking.settings_check import problems
from hub_erp.shipping.tracking.types.service_row import ServiceRow

LISTED = {"EasyPost": True, "Free": False}


def row(service, index=1, enabled=True, has_key=True):
	return ServiceRow(index=index, service=service, enabled=enabled, has_key=has_key)


def test_a_table_of_listed_providers_with_their_keys_has_no_problem():
	assert problems([row("EasyPost"), row("Free", 2, has_key=False)], LISTED) == []


def test_an_enabled_row_that_needs_a_key_and_has_none_is_refused():
	assert problems([row("EasyPost", 3, has_key=False)], LISTED) == [
		"Row 3: EasyPost needs an API key. Add its key, or turn the row off."
	]


def test_a_row_that_is_off_may_have_no_key():
	assert problems([row("EasyPost", enabled=False, has_key=False)], LISTED) == []


def test_a_provider_no_app_lists_is_refused():
	assert problems([row("Gone", 2)], LISTED) == [
		"Row 2: Gone is not a tracking provider an installed app lists."
	]


@pytest.mark.parametrize("enabled", [True, False])
def test_a_provider_on_two_rows_is_refused_whether_or_not_the_rows_are_on(enabled):
	found = problems([row("EasyPost"), row("EasyPost", 2, enabled=enabled)], LISTED)

	assert found == ["Row 2: EasyPost is on two rows. Keep one row for each provider."]

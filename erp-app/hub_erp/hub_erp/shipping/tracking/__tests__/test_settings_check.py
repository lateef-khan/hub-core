# License: MIT
"""What Tracking Settings must hold when it is saved (docs/erp-app/tracking/providers.md, "Tracking Settings")."""

from hub_erp.shipping.tracking.settings_check import problems
from hub_erp.shipping.tracking.types.service_row import ServiceRow

LISTED = {"EasyPost", "Other", "FedEx"}
NEEDS_SECRET = {"FedEx"}


def row(service, index=1, has_key=True, has_secret=False):
	return ServiceRow(index=index, service=service, has_key=has_key, has_secret=has_secret)


def test_a_table_of_listed_providers_with_their_keys_has_no_problem():
	assert problems([row("EasyPost"), row("Other", 2)], LISTED) == []


def test_a_row_with_no_key_is_refused():
	assert problems([row("Other", 3, has_key=False)], LISTED) == [
		"Row 3: Other needs an API key. Add its key, or remove the row."
	]


def test_a_provider_no_app_lists_is_refused():
	assert problems([row("Gone", 2)], LISTED) == [
		"Row 2: Gone is not a tracking provider an installed app lists."
	]


def test_a_provider_on_two_rows_is_refused():
	found = problems([row("EasyPost"), row("EasyPost", 2)], LISTED)

	assert found == ["Row 2: EasyPost is on two rows. Keep one row for each provider."]


def test_a_provider_that_logs_in_with_a_secret_key_is_refused_without_one():
	assert problems([row("FedEx", 2)], LISTED, NEEDS_SECRET) == [
		"Row 2: FedEx needs a Secret Key. Add its Secret Key, or remove the row."
	]


def test_a_provider_that_logs_in_with_a_secret_key_and_has_both_has_no_problem():
	assert problems([row("FedEx", has_secret=True), row("EasyPost", 2)], LISTED, NEEDS_SECRET) == []

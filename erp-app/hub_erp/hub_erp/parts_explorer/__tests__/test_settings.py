# License: MIT

from unittest import mock

import pytest

from hub_erp.parts_explorer import settings as module


@pytest.fixture
def saved():
	"""The value of "Max rows per call" on the site; set `saved.value`."""
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_single_value.side_effect = lambda doctype, field: (
			saved.value if field == "max_rows_per_call" else None
		)
		saved.value = 100
		yield saved


def test_the_limit_is_the_value_saved_in_the_settings(saved):
	assert module.max_rows_per_call() == 100


@pytest.mark.parametrize("value", [None, 0, "", -5])
def test_a_site_that_has_not_saved_a_limit_gets_the_default(saved, value):
	saved.value = value
	assert module.max_rows_per_call() == module.DEFAULT_MAX_ROWS


@pytest.mark.parametrize(
	("requested", "rows"),
	[(None, 100), ("", 100), (25, 25), ("25", 25), (100, 100), (101, 100), (100000, 100), (0, 1), (-3, 1)],
)
def test_a_users_page_length_is_between_one_and_the_limit(saved, requested, rows):
	assert module.page_length(requested) == rows

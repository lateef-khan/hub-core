# License: MIT
"""The ranking steps of an "Offer in Turn" rule to contractors: its step rows, as the Assignment Offer Step form says
each column works."""

from unittest import mock

import pytest

from hub_erp.service.contractors import rules as module
from hub_erp.service.contractors.ranking import RankingSteps


@pytest.fixture(autouse=True)
def numbers():
	"""Frappe's `cint` and `flt`, for the numbers a row holds."""
	with (
		mock.patch.object(module, "cint", lambda value: int(value or 0)),
		mock.patch.object(module, "flt", lambda value: float(value or 0)),
	):
		yield


def test_the_rows_rank_in_their_order_and_a_step_with_no_row_is_off():
	steps = module.steps_of([{"step": "Price"}, {"step": "Area"}])

	assert steps == RankingSteps(
		use_preferred=False,
		use_area=True,
		use_skills=False,
		use_price=True,
		order=("Price", "Area"),
	)


def test_leave_out_and_number_set_each_steps_own_limit():
	steps = module.steps_of(
		[
			{"step": "Preferred", "leave_out": 0, "number": 0},
			{"step": "Area", "leave_out": 1, "number": 3},
			{"step": "Skills", "leave_out": 1, "number": 0},
			{"step": "Price", "leave_out": 1, "number": 150},
		]
	)

	assert (
		steps.area_required,
		steps.postal_prefix_length,
		steps.must_have_required,
		steps.max_estimate,
	) == (
		True,
		3,
		True,
		150.0,
	)


def test_a_price_number_with_leave_out_off_keeps_every_estimate():
	steps = module.steps_of([{"step": "Price", "leave_out": 0, "number": 150}])

	assert steps.max_estimate == 0.0


def test_with_no_area_row_the_preferred_rows_number_is_the_postal_code_characters_compared():
	assert module.steps_of([{"step": "Preferred", "number": 3}]).postal_prefix_length == 3
	assert (
		module.steps_of(
			[{"step": "Preferred", "number": 5}, {"step": "Area", "number": 3}]
		).postal_prefix_length
		== 3
	)

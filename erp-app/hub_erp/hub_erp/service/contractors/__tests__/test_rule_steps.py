# License: MIT
"""The ranking steps of an "Offer in Turn" rule to contractors: its on/off settings, as the old Contractor Assignment
Rule's form says each one works."""

from unittest import mock

import pytest

from hub_erp.service.contractors import rules as module
from hub_erp.service.contractors.ranking import RankingSteps


@pytest.fixture(autouse=True)
def numbers():
	"""The framework's `cint` and `flt`, for the numbers a rule holds."""
	with (
		mock.patch.object(module, "cint", lambda value: int(value or 0)),
		mock.patch.object(module, "flt", lambda value: float(value or 0)),
	):
		yield


def test_a_step_that_is_off_is_off_and_the_leave_out_settings_are_read():
	rule = module.rule_of(
		{
			"name": "Austin rule",
			"use_preferred": 0,
			"use_area": 1,
			"area_required": 1,
			"postal_prefix_length": 3,
			"use_skills": 1,
			"must_have_required": 1,
			"use_price": 1,
			"max_estimate": 150,
		}
	)

	assert rule.steps == RankingSteps(
		use_preferred=False,
		use_area=True,
		area_required=True,
		postal_prefix_length=3,
		use_skills=True,
		must_have_required=True,
		use_price=True,
		max_estimate=150.0,
	)


def test_a_rule_with_every_step_off_ranks_by_nothing_but_the_name():
	assert module.rule_of({"name": "Austin rule"}).steps == RankingSteps(
		use_preferred=False, use_area=False, use_skills=False, use_price=False
	)

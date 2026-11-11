# License: MIT
"""Which of today's six tabs the patch hands to the "Ship queue" point. The names and filters are the ones Hub Core
made them with before points (data/hubcore-fulfillment-model-design, section 4): a tab that still has its first
filters becomes the point's, and a tab staff changed or deleted stays as they left it."""

import json

from hub_erp.shipping.patches import make_ship_queue_point as module


class Row(dict):
	__getattr__ = dict.get


def layout(name, filter_name, filters):
	return Row(name=name, filter_name=filter_name, filters=json.dumps(filters))


def stage_is(stage):
	return ["Sales Order", "ship_stage", "=", stage]


TODAY = [
	layout("LF-1", "Ship queue: Awaiting payment", [stage_is("Awaiting payment")]),
	layout("LF-2", "Ship queue: Ready", [stage_is("Ready")]),
	layout("LF-3", "Ship queue: Back ordered", [stage_is("Back ordered")]),
	layout("LF-4", "Ship queue: Picking", [stage_is("Picking")]),
	layout("LF-5", "Ship queue: On hold", [stage_is("On hold")]),
	layout(
		"LF-6",
		"Ship queue: Shipped (7 days)",
		[stage_is("Shipped"), ["Sales Order", "last_shipped_on", "Timespan", "last 7 days"]],
	),
]


def test_each_of_todays_six_tabs_with_its_first_filters_goes_to_the_point():
	assert module.old_tabs(TODAY) == {
		"Awaiting payment": "LF-1",
		"Ready": "LF-2",
		"Back ordered": "LF-3",
		"Picking": "LF-4",
		"On hold": "LF-5",
		"Shipped": "LF-6",
	}


def test_a_tab_staff_changed_or_renamed_stays_theirs():
	changed = layout(
		"LF-2", "Ship queue: Ready", [stage_is("Ready"), ["Sales Order", "customer", "=", "C-1"]]
	)
	renamed = layout("LF-3", "Waiting", [stage_is("Back ordered")])
	assert module.old_tabs([changed, renamed, TODAY[0]]) == {"Awaiting payment": "LF-1"}


def test_the_point_shows_only_the_stages_whose_old_tab_it_took_under_todays_names():
	rows = module.point_rows({"Ready": "LF-2", "Shipped": "LF-6"})
	assert [(row["tab_name"], row["show"]) for row in rows] == [
		("Ship queue: Awaiting payment", 0),
		("Ship queue: Back ordered", 0),
		("Ship queue: On hold", 0),
		("Ship queue: Picking", 0),
		("Ship queue: Ready", 1),
		("Ship queue: Shipped (7 days)", 1),
	]

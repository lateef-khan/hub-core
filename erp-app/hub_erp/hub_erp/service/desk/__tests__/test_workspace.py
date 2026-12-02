# License: MIT

import json

from hub_erp.service.desk import workspace as module


def blocks_of(kind):
	return [block["data"] for block in module.content() if block["type"] == kind]


def test_every_block_of_the_layout_names_a_card_a_list_or_a_shortcut_the_workspace_has():
	assert [data["number_card_name"] for data in blocks_of("number_card")] == [c.label for c in module.CARDS]
	assert [data["quick_list_name"] for data in blocks_of("quick_list")] == [
		row["label"] for row in module.QUICK_LISTS
	]
	assert [data["shortcut_name"] for data in blocks_of("shortcut")] == [
		row["label"] for row in module.SHORTCUTS
	]


def test_the_layout_fills_the_twelve_columns_of_a_row():
	assert sum(data["col"] for data in blocks_of("number_card")) == 12
	assert sum(data["col"] for data in blocks_of("quick_list")) == 12


def shown(stats_filter, task):
	"""Whether a Task passes a shortcut's `stats_filter`, read as the framework reads its `[doctype, field, operator, value]` rows."""
	for _doctype, field, operator, value in json.loads(stats_filter):
		have = task.get(field)
		if operator == "in":
			passes = have in value
		elif operator == "is":
			passes = bool(have) == (value == "set")
		else:
			passes = have == value

		if not passes:
			return False

	return True


def test_results_to_review_lists_a_contractors_finished_job_and_not_a_project_task_or_a_late_job():
	stats_filter = module.RESULTS_TO_REVIEW["stats_filter"]
	tasks = {
		"waiting": {"status": "Pending Review", "review_date": "2026-11-07", "contractor": "Acme Repair"},
		"waiting, past its Review Date": {
			"status": "Overdue",
			"review_date": "2026-11-01",
			"contractor": "Acme Repair",
		},
		"late, not finished": {"status": "Overdue", "review_date": None, "contractor": "Acme Repair"},
		"a project's own Task": {"status": "Pending Review", "review_date": "2026-11-07", "contractor": None},
	}

	listed = [name for name, task in tasks.items() if shown(stats_filter, task)]

	assert listed == ["waiting", "waiting, past its Review Date"]

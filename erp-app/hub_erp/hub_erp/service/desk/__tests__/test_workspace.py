# License: MIT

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


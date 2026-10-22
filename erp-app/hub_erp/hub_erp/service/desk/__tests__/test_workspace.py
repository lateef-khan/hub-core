# License: MIT

from hub_erp.service.agent_access.rights import USER as AGENT_USER
from hub_erp.service.desk import workspace as module


def blocks_of(kind):
	return [block["data"] for block in module.content() if block["type"] == kind]


def test_the_service_desk_has_five_cards_two_lists_and_six_shortcuts():
	assert [card.label for card in module.CARDS] == [
		"Open cases",
		"Past SLA",
		"Open claims",
		"Visits to do",
		"Agent drafts to review",
	]
	assert [row["label"] for row in module.QUICK_LISTS] == ["My open cases", "My visits"]
	assert [row["label"] for row in module.SHORTCUTS] == [
		"Find a customer",
		"New case",
		"Warranty claims",
		"Visit calendar",
		"Installed base",
		"RMAs",
	]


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


def test_the_review_queue_counts_the_claims_the_agent_made_that_no_person_has_taken():
	card = next(card for card in module.CARDS if card.label == "Agent drafts to review")

	assert card.document_type == "Warranty Claim"
	assert ["Warranty Claim", "workflow_state", "=", "Proposed"] in card.filters
	assert ["Warranty Claim", "owner", "=", AGENT_USER] in card.filters

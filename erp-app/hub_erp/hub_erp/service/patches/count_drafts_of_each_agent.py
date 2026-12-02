# License: MIT
"""Points the "Agent drafts to review" Number Card at the drafts of each AI agent's own user.

The card was made once (`service/desk/workspace.py`) to count the drafts of the shared agent user
`hub-agent@erp.invalid`, which Hub Core no longer uses: each agent drafts as its own user (`ai_agents/identity.py`).
This sets the card's filters to the ones a new site gets, only when they are still the old ones. A card the company
changed or deleted is left as it is; the framework's Patch Log keeps this from running again.
"""

import json

import frappe

from hub_erp.service.desk.workspace import AGENT_DRAFTS, CARDS

NUMBER_CARD = "Number Card"
OLD_FILTERS = [
	["Warranty Claim", "workflow_state", "=", "Proposed"],
	["Warranty Claim", "owner", "=", "hub-agent@erp.invalid"],
]


def execute():
	saved = frappe.db.get_value(NUMBER_CARD, AGENT_DRAFTS, "filters_json")
	if not saved or json.loads(saved) != OLD_FILTERS:
		return

	[card] = [card for card in CARDS if card.label == AGENT_DRAFTS]
	frappe.db.set_value(NUMBER_CARD, AGENT_DRAFTS, "filters_json", json.dumps(card.filters))

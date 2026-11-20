# License: MIT

import json
from unittest import mock

import pytest

from hub_erp.service.patches import count_drafts_of_each_agent as module

PROPOSED = ["Warranty Claim", "workflow_state", "=", "Proposed"]
OLD = [PROPOSED, ["Warranty Claim", "owner", "=", "hub-agent@erp.invalid"]]
NEW = [PROPOSED, ["Warranty Claim", "owner", "like", "hub-ai-%@erp.invalid"]]


@pytest.fixture
def site():
	with mock.patch.object(module, "frappe") as frappe:
		yield frappe


def test_the_card_that_counted_the_shared_agents_drafts_counts_each_agents(site):
	site.db.get_value.return_value = json.dumps(OLD)

	module.execute()

	site.db.set_value.assert_called_once_with(
		"Number Card", "Agent drafts to review", "filters_json", json.dumps(NEW)
	)


@pytest.mark.parametrize("filters", [None, json.dumps([PROPOSED]), json.dumps(NEW)])
def test_a_card_the_company_changed_or_deleted_is_left_alone(site, filters):
	site.db.get_value.return_value = filters

	module.execute()

	site.db.set_value.assert_not_called()

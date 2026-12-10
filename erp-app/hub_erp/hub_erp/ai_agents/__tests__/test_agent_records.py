# License: MIT
"""The AI Agent records follow the company apps' `hub_erp_agents` and `agents.yaml`; Enabled is the agent user's own
box (docs/erp-app/ai-agents.md)."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ai_agents import agent_records
from hub_erp.ai_agents.types.agent_entry import AgentEntry
from hub_erp.ai_agents.types.listed_agent import ListedAgent

DRAFTER = ListedAgent(
	"acme_custom",
	AgentEntry(
		name="mail-drafter",
		title="Mail drafter",
		module="acme_custom.agents.mail_drafter",
		kind="workflow",
		schedule="*/15 7-17 * * *",
		items=True,
	),
)
HELPER = ListedAgent(
	"acme_custom", AgentEntry(name="helper", module="acme_custom.agents.helper", kind="agent")
)


class Site:
	"""Users' Enabled boxes and AI Agent records in memory."""

	def __init__(self, users):
		self.users = dict(users)
		self.records: dict[str, dict] = {}

	def ensure(self, doctype, name, values):
		record = self.records.setdefault(name, {})
		changed = {field: value for field, value in values.items() if record.get(field) != value}
		record.update(changed)
		return "updated" if changed else None

	def get_value(self, doctype, name, field):
		if doctype == "User":
			return self.users.get(name)

		return self.records.get(name, {}).get(field)

	def get_all(self, doctype, filters, pluck):
		return [name for name, record in self.records.items() if record.get("listed") == filters["listed"]]


@pytest.fixture
def site():
	site = Site(
		{
			"hub-ai-mail-drafter@erp.invalid": 1,
			"hub-ai-helper@erp.invalid": 0,
			"hub-ai-guest@erp.invalid": 1,
		}
	)
	with (
		mock.patch.object(agent_records, "frappe") as frappe,
		mock.patch.object(agent_records, "ensure_document", side_effect=site.ensure),
	):
		frappe.db.get_value.side_effect = site.get_value
		frappe.db.set_value.side_effect = lambda doctype, name, field, value: site.records[name].update(
			{field: value}
		)
		frappe.get_all.side_effect = site.get_all
		site.frappe = frappe
		yield site


def test_setup_writes_an_agno_record_for_each_entry_and_an_open_webui_record_for_each_other_agent(site):
	agent_records.sync_agent_records([DRAFTER, HELPER], ["mail-drafter", "helper", "guest"])

	assert site.records == {
		"mail-drafter": {
			"agent_name": "mail-drafter",
			"user": "hub-ai-mail-drafter@erp.invalid",
			"role": "Hub AI mail-drafter",
			"enabled": 1,
			"listed": 1,
			"service": "Agno",
			"title": "Mail drafter",
			"kind": "Workflow",
			"app": "acme_custom",
			"module": "acme_custom.agents.mail_drafter",
			"schedule": "*/15 7-17 * * *",
			"items": True,
		},
		"helper": {
			"agent_name": "helper",
			"user": "hub-ai-helper@erp.invalid",
			"role": "Hub AI helper",
			"enabled": 0,
			"listed": 1,
			"service": "Agno",
			"title": "helper",
			"kind": "Agent",
			"app": "acme_custom",
			"module": "acme_custom.agents.helper",
			"schedule": "",
			"items": False,
		},
		"guest": {
			"agent_name": "guest",
			"user": "hub-ai-guest@erp.invalid",
			"role": "Hub AI guest",
			"enabled": 1,
			"listed": 1,
			"service": "Open WebUI",
			"title": "guest",
			"kind": "Agent",
			"app": "",
			"module": "",
			"schedule": "",
			"items": False,
		},
	}


def test_an_agent_whose_user_the_site_lacks_gets_its_record_once_setup_makes_the_user(site):
	del site.users["hub-ai-helper@erp.invalid"]

	assert agent_records.sync_agent_records([DRAFTER, HELPER], None) == ["mail-drafter"]

	site.users["hub-ai-helper@erp.invalid"] = 1
	assert agent_records.sync_agent_records([DRAFTER, HELPER], None) == ["helper"]


def test_an_agent_no_list_has_any_more_keeps_its_record_marked_not_listed(site):
	agent_records.sync_agent_records([DRAFTER, HELPER], ["mail-drafter", "helper", "guest"])

	changed = agent_records.sync_agent_records([DRAFTER], ["mail-drafter"])

	assert sorted(changed) == ["guest", "helper"]
	assert {name: record["listed"] for name, record in site.records.items()} == {
		"mail-drafter": 1,
		"helper": 0,
		"guest": 0,
	}


def test_migrate_writes_the_entries_and_marks_nothing_as_it_does_not_know_agents_yaml(site):
	agent_records.sync_agent_records([DRAFTER, HELPER], ["mail-drafter", "helper", "guest"])

	agent_records.sync_agent_records([DRAFTER], None)

	assert {name: record["listed"] for name, record in site.records.items()} == {
		"mail-drafter": 1,
		"helper": 1,
		"guest": 1,
	}


def test_an_admin_who_turns_an_agents_user_off_in_the_user_form_turns_its_record_off(site):
	agent_records.sync_agent_records([DRAFTER], None)

	agent_records.follow_user(SimpleNamespace(name="hub-ai-mail-drafter@erp.invalid", enabled=0))

	assert site.records["mail-drafter"]["enabled"] == 0


def test_saving_the_record_turns_the_agents_user_on_or_off_once(site):
	user = SimpleNamespace(enabled=1, save=mock.Mock())
	site.frappe.get_doc.return_value = user

	agent_records.turn_user("hub-ai-mail-drafter@erp.invalid", 0)
	agent_records.turn_user("hub-ai-mail-drafter@erp.invalid", 0)

	site.frappe.get_doc.assert_called_with("User", "hub-ai-mail-drafter@erp.invalid")
	assert user.enabled == 0
	user.save.assert_called_once_with()

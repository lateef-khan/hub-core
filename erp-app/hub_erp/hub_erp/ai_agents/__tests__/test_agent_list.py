# License: MIT
"""The ERP's list of Agno agents comes from `hub_erp_agents` in each installed app's hooks.py
(docs/erp-app/ai-agents.md)."""

import json
from pathlib import Path
from unittest import mock

import pytest

from hub_erp.ai_agents import agent_list
from hub_erp.ai_agents.types.agent_entry import AgentEntry
from hub_erp.ai_agents.types.agent_list_error import AgentListError
from hub_erp.ai_agents.types.listed_agent import ListedAgent

MAIL_DRAFTER = {
	"name": "mail-drafter",
	"title": "Mail drafter",
	"module": "acme_custom.agents.mail_drafter",
	"kind": "workflow",
	"schedule": "*/15 7-17 * * *",
	"items": True,
	"rights": {"Customer": ["dealer_check"], "Delivery Note": ["tracking_lookup"]},
}
HELPER = {"name": "helper", "module": "acme_custom.agents.helper", "kind": "agent"}
AGNO_TEST_LIST = Path(__file__).resolve().parents[5] / "agno-image" / "test" / "agents.json"


def _load(hooks_by_app, folders=None):
	"""`hooks_by_app`: each installed app, in install order, with its `hub_erp_agents`. `folders`: the agent packages
	the apps have, as `<app>/<path>`; every module's folder when None."""
	with (
		mock.patch.object(agent_list, "frappe") as frappe,
		mock.patch.object(agent_list.os.path, "isdir") as isdir,
	):
		frappe.get_installed_apps.return_value = list(hooks_by_app)
		frappe.get_hooks.side_effect = lambda key, app_name: (
			hooks_by_app[app_name] if key == "hub_erp_agents" else []
		)
		frappe.get_app_path.side_effect = lambda app, *parts: "/".join((app, *parts))
		isdir.side_effect = lambda path: folders is None or path in folders
		return agent_list.load_agent_list()


def test_each_apps_entries_are_listed_with_their_app_in_install_order():
	agents = _load({"frappe": [], "hub_erp": [], "acme_custom": [MAIL_DRAFTER, HELPER]})

	assert agents == [
		ListedAgent(
			"acme_custom",
			AgentEntry(
				name="mail-drafter",
				title="Mail drafter",
				module="acme_custom.agents.mail_drafter",
				kind="workflow",
				schedule="*/15 7-17 * * *",
				items=True,
				rights={"Customer": ["dealer_check"], "Delivery Note": ["tracking_lookup"]},
			),
		),
		ListedAgent(
			"acme_custom", AgentEntry(name="helper", module="acme_custom.agents.helper", kind="agent")
		),
	]


def test_no_app_with_the_key_is_an_empty_list():
	assert _load({"frappe": None, "hub_erp": []}) == []


@pytest.mark.parametrize(
	("entry", "message"),
	[
		pytest.param(
			{**HELPER, "enabled": True},
			"'helper' in hub_erp_agents of acme_custom has enabled",
			id="unknown field",
		),
		pytest.param(
			{"name": "helper", "kind": "agent"},
			"'helper' in hub_erp_agents of acme_custom has no module",
			id="no module",
		),
		pytest.param(
			{**HELPER, "name": "Helper"},
			"The name 'Helper' in hub_erp_agents of acme_custom must be lower-case",
			id="upper case name",
		),
		pytest.param({**HELPER, "kind": "team"}, "must be agent or workflow, not 'team'", id="unknown kind"),
		pytest.param(
			{**HELPER, "rights": {"Customer": "read"}}, "rights of 'helper'", id="rights not a list"
		),
		pytest.param(
			{**HELPER, "chat": "often"},
			"The chat of 'helper'.*must be True or False",
			id="chat not a bool",
		),
		pytest.param(
			{**HELPER, "items": "yes"},
			"The items of 'helper' .* must be True or False",
			id="items not a bool",
		),
		pytest.param("helper", "must be a dict, not 'helper'", id="not a dict"),
	],
)
def test_an_entry_of_the_wrong_shape_stops_with_what_to_change(entry, message):
	with pytest.raises(AgentListError, match=message.replace("(", r"\(")):
		_load({"acme_custom": [entry]})


def test_a_module_outside_the_apps_own_agents_package_stops():
	with pytest.raises(AgentListError, match="must be inside acme_custom.agents"):
		_load({"acme_custom": [{**HELPER, "module": "acme_custom.helper"}]})


def test_a_module_whose_folder_the_app_does_not_have_stops():
	with pytest.raises(
		AgentListError, match="acme_custom.agents.helper of 'helper'.*is not a folder of the app"
	):
		_load({"acme_custom": [HELPER]}, folders={"acme_custom/agents/mail_drafter"})


def test_a_schedule_that_is_not_a_cron_line_stops():
	with pytest.raises(AgentListError, match="schedule of 'helper'.*'every hour'"):
		_load({"acme_custom": [{**HELPER, "schedule": "every hour"}]})


def test_items_without_a_schedule_stops():
	with pytest.raises(
		AgentListError, match="'helper' in hub_erp_agents of acme_custom has items but no schedule"
	):
		_load({"acme_custom": [{**HELPER, "items": True}]})


def test_one_name_in_two_entries_stops_even_in_two_apps():
	with pytest.raises(AgentListError, match="'helper' is in hub_erp_agents twice"):
		_load({"acme_custom": [HELPER], "acme_extra": [{**HELPER, "module": "acme_extra.agents.helper"}]})


def test_two_names_that_give_one_key_stop():
	mail_drafter_2 = {**HELPER, "name": "mail_drafter", "module": "acme_custom.agents.mail_drafter_2"}

	with pytest.raises(
		AgentListError,
		match="'mail-drafter' and 'mail_drafter' .* give one key, ERPNEXT_AGENT_AUTH_MAIL_DRAFTER",
	):
		_load({"acme_custom": [MAIL_DRAFTER, mail_drafter_2]})


def test_chat_on_a_workflow_stops():
	with pytest.raises(
		AgentListError, match="'mail-drafter' in hub_erp_agents of acme_custom is a workflow with chat"
	):
		_load({"acme_custom": [{**MAIL_DRAFTER, "chat": True}]})


def test_chat_on_two_entries_stops():
	with pytest.raises(AgentListError, match="'helper' and 'writer' in hub_erp_agents both have chat"):
		_load(
			{
				"acme_custom": [
					{**HELPER, "chat": True},
					{**HELPER, "name": "writer", "module": "acme_custom.agents.writer", "chat": True},
				]
			}
		)


def test_the_agno_images_test_list_holds_whole_checked_entries_each_with_its_app():
	"""agno-image/test/agents.json is the list the Agno loader's tests read: what the ERP writes for Agno, each entry of
	hub_erp_agents whole, with its app."""
	rows = json.loads(AGNO_TEST_LIST.read_text())
	agents = [
		ListedAgent(
			row["app"], agent_list.entry_of(row["app"], {key: row[key] for key in row if key != "app"})
		)
		for row in rows
	]

	agent_list.check_agents(agents)

	assert [{"app": agent.app, **agent.entry.model_dump()} for agent in agents] == rows

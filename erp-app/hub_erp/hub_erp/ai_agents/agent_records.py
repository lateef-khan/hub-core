# License: MIT
"""The AI Agent records: one per agent the ERP knows, written from the company apps' `hub_erp_agents` and the agents
of `agents.yaml` that sign in to the ERP (docs/erp-app/ai-agents.md).

Setup and migrate write only what the lists say. Enabled mirrors the agent's user; Paused, Effort and the Ask AI roles
belong to the admin, and no list or code sets them. An agent gets its record once its user is there: site setup makes the user.
"""

from collections.abc import Iterable, Sequence

import frappe

from hub_erp.ai_agents.agent_list import load_agent_list
from hub_erp.ai_agents.identity import agent_of, role_of, user_of
from hub_erp.ai_agents.types.listed_agent import ListedAgent
from hub_erp.shared.ensure_document import ensure_document

AI_AGENT = "AI Agent"
AGNO = "Agno"
OPEN_WEBUI = "Open WebUI"


def sync_agent_records(listed: Sequence[ListedAgent], every_agent: Iterable[str] | None) -> list[str]:
	"""Make or update the record of each agent of `every_agent`, and mark the others not listed. An agent of `listed`
	(`hub_erp_agents`) is Agno's; any other is an agent of `agents.yaml`. `every_agent` None: the run does not know
	`agents.yaml` (migrate), so only `listed` is written and no record is marked. Returns the agents whose record
	changed."""
	changed = [
		app_agent.entry.name
		for app_agent in listed
		if _write(
			app_agent.entry.name,
			{
				"service": AGNO,
				"title": app_agent.entry.title or app_agent.entry.name,
				"kind": app_agent.entry.kind.capitalize(),
				"app": app_agent.app,
				"module": app_agent.entry.module,
				"schedule": app_agent.entry.schedule,
				"items": app_agent.entry.items,
			},
		)
	]

	if every_agent is None:
		return changed

	in_hooks = {app_agent.entry.name for app_agent in listed}
	open_webui = [agent for agent in every_agent if agent not in in_hooks]
	open_webui_values = {
		"service": OPEN_WEBUI,
		"kind": "Agent",
		"app": "",
		"module": "",
		"schedule": "",
		"items": False,
	}
	changed += [agent for agent in open_webui if _write(agent, {**open_webui_values, "title": agent})]

	kept = in_hooks | set(open_webui)
	for agent in frappe.get_all(AI_AGENT, filters={"listed": 1}, pluck="name"):
		if agent not in kept and ensure_document(AI_AGENT, agent, {"listed": 0}):
			changed.append(agent)

	return changed


def sync_from_hooks() -> None:
	"""`after_migrate` hook: the records of `hub_erp_agents`, so a deploy that changes the list shows it at once."""
	sync_agent_records(load_agent_list(), None)


def turn_user(user: str, enabled: int) -> None:
	"""Enabled of a record is the Enabled box of the agent's user: saving the record turns the user on or off."""
	doc = frappe.get_doc("User", user)

	if bool(doc.enabled) != bool(enabled):
		doc.enabled = enabled
		doc.save()


def follow_user(user, _method=None) -> None:
	"""`on_update` of User: an admin who turns an agent's user on or off in the User form turns its record too. It
	writes the field alone, because the record only mirrors the user here and its own save would write the user back."""
	agent = agent_of(user.name)

	if agent and frappe.db.get_value(AI_AGENT, agent, "enabled") not in (None, user.enabled):
		frappe.db.set_value(AI_AGENT, agent, "enabled", user.enabled)


def _write(agent: str, values: dict) -> bool:
	user = user_of(agent)
	enabled = frappe.db.get_value("User", user, "enabled")

	if enabled is None:
		return False

	values = {
		"agent_name": agent,
		"user": user,
		"role": role_of(agent),
		"enabled": enabled,
		"listed": 1,
		**values,
	}
	return bool(ensure_document(AI_AGENT, agent, values))

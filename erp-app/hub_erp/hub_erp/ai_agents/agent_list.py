# License: MIT
"""The ERP's list of Agno agents: the entries of `hub_erp_agents` in the hooks.py of every installed app, in install
order (docs/erp-app/ai-agents.md). Each entry is checked whole, and a bad one stops setup or migrate with a message that
names its app, the entry and what to change.
"""

import os
from collections.abc import Mapping, Sequence

import frappe
from croniter import croniter
from pydantic import ValidationError

from hub_erp.ai_agents.identity import key_of
from hub_erp.ai_agents.types.agent_entry import AgentEntry
from hub_erp.ai_agents.types.agent_list_error import AgentListError
from hub_erp.ai_agents.types.listed_agent import ListedAgent

KEY = "hub_erp_agents"


def load_agent_list() -> list[ListedAgent]:
	"""Every installed app's entries, checked. Empty when no app sets the key."""
	agents = [
		ListedAgent(app, entry_of(app, entry))
		for app in frappe.get_installed_apps()
		for entry in frappe.get_hooks(KEY, app_name=app) or []
	]
	check_agents(agents)

	for agent in agents:
		if not os.path.isdir(frappe.get_app_path(agent.app, *agent.entry.module.split(".")[1:])):
			raise AgentListError(
				f"The module {agent.entry.module} of '{agent.entry.name}' in {KEY} of {agent.app} is not a folder of "
				f"the app. Make the package, or fix the module."
			)

	return agents


def entry_of(app: str, entry) -> AgentEntry:
	"""One entry of the hook key as an AgentEntry, or AgentListError with the first problem in words."""
	try:
		return AgentEntry.model_validate(entry)
	except ValidationError as error:
		raise AgentListError(_what_to_change(app, entry, error)) from error


def check_agents(agents: Sequence[ListedAgent]) -> None:
	"""The rules across entries, and the ones a field's type cannot say. Raises AgentListError for the first broken
	one."""
	names: set[str] = set()
	by_key: dict[str, str] = {}
	chat: list[str] = []

	for app, entry in agents:
		_check_entry(app, entry)
		_check_unique(entry, names, by_key)
		_check_chat_kind(app, entry)
		if entry.chat:
			chat.append(entry.name)

	if len(chat) > 1:
		raise AgentListError(
			f"'{chat[0]}' and '{chat[1]}' in {KEY} both have chat. The Ask AI chat talks to one agent: keep chat on one."
		)


def _check_entry(app: str, entry: AgentEntry) -> None:
	if not entry.module.startswith(f"{app}.agents."):
		raise AgentListError(
			f"The module of '{entry.name}' in {KEY} of {app} must be inside {app}.agents, such as "
			f"{app}.agents.{entry.name.replace('-', '_')}, not {entry.module}."
		)

	if entry.schedule and not croniter.is_valid(entry.schedule):
		raise AgentListError(
			f"The schedule of '{entry.name}' in {KEY} of {app} is not a cron line: {entry.schedule!r}."
		)

	if entry.items and not entry.schedule:
		raise AgentListError(
			f"'{entry.name}' in {KEY} of {app} has items but no schedule. Give it a schedule, or drop items."
		)


def _check_unique(entry: AgentEntry, names: set[str], by_key: dict[str, str]) -> None:
	if entry.name in names:
		raise AgentListError(f"'{entry.name}' is in {KEY} twice. Each agent has one entry.")

	names.add(entry.name)
	other = by_key.setdefault(key_of(entry.name), entry.name)

	if other != entry.name:
		raise AgentListError(
			f"'{other}' and '{entry.name}' in {KEY} give one key, {key_of(entry.name)}. Rename one of them."
		)


def _check_chat_kind(app: str, entry: AgentEntry) -> None:
	if entry.chat and entry.kind != "agent":
		raise AgentListError(
			f"'{entry.name}' in {KEY} of {app} is a workflow with chat. The Ask AI chat talks to an agent."
		)


def _what_to_change(app: str, entry, error: ValidationError) -> str:
	if not isinstance(entry, Mapping):
		return f"Each entry of {KEY} in {app} must be a dict, not {entry!r}."

	problem = error.errors()[0]
	field = str(problem["loc"][0]) if problem["loc"] else ""
	name = entry.get("name") or "an entry"
	where = f"'{name}' in {KEY} of {app}"

	if problem["type"] == "extra_forbidden":
		return f"{where} has {field}. Its fields are {', '.join(AgentEntry.model_fields)}."

	if problem["type"] == "missing":
		return f"{where} has no {field}."

	if field == "name":
		return (
			f"The name {entry.get('name')!r} in {KEY} of {app} must be lower-case letters, digits, - and _."
		)

	if field == "kind":
		return f"The kind of {where} must be agent or workflow, not {entry.get('kind')!r}."

	if field == "chat":
		return f"The chat of {where} must be True or False, not {entry.get('chat')!r}."

	if field == "items":
		return f"The items of {where} must be True or False, not {entry.get('items')!r}."

	if field == "rights":
		return f"The rights of {where} must be a dict of DocType to a list of rights, such as {{'Customer': ['read']}}."

	return f"The {field} of {where} must be text, not {problem['input']!r}."

"""The company's agents: the entries of /srv/agno/agents.json (the ERP's `hub_erp_agents`, each with its app), their
packages under /srv/agno/apps, the rule that each entry's keyed tools send only its own key, and the rules for a workflow
the ERP runs by its name. Read agno-image/README.md.
"""

import importlib
import sys
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.os import AgentOS
from agno.os.authz import Authorization
from agno.os.interfaces.agui import AGUI
from agno.run.agent import RunInput
from agno.session import AgentSession
from agno.team import Team
from agno.workflow import Condition, Loop, Parallel, Router, Step, Steps, Workflow
from agno.workflow.types import OnError
from pydantic import TypeAdapter, ValidationError

from app.types.manifest_entry import ManifestEntry
from hub_agno.agent_key_tools import LOADING_ENTRY, AgentKeyTools
from hub_agno.intent.interface import intent_interfaces
from hub_agno.types.loading_entry import LoadingEntry

HOME = Path(__file__).resolve().parent.parent
MANIFEST = HOME / "agents.json"
APPS_DIR = HOME / "apps"

AGENT_OS_ID = "hub-agno"
RUN_NOTE_ALGORITHM = "EdDSA"
ENTRIES = TypeAdapter(list[ManifestEntry])
SERVED = {"agent": ("AGENT", Agent), "workflow": ("WORKFLOW", Workflow)}
ITEMS = "ITEMS"
ITEMS_SUFFIX = "-items"
ONCE = 'Step(..., max_retries=0, human_review=HumanReview(on_error="fail"))'


@dataclass
class CompanyAgents:
	agents: list[Agent]
	workflows: list[Workflow]
	keyed_tools: list[AgentKeyTools]

	def agent_keys(self, key_name: str | None = None) -> list[tuple[str, str]]:
		"""Return (agent, key variable) once for each entry's own key, of key_name or of every key name."""
		pairs = [
			(toolkit.agent_id, key_variable(toolkit.key_name, toolkit.agent_id))
			for toolkit in self.keyed_tools
			if key_name in (None, toolkit.key_name)
		]

		return list(dict.fromkeys(pairs))


def key_variable(key_name: str, agent_id: str) -> str:
	return f"{key_name}_{agent_id.upper().replace('-', '_')}"


def read_manifest(manifest: Path) -> list[ManifestEntry]:
	"""Return the entries of agents.json. No file: no entry."""
	if not manifest.is_file():
		return []

	try:
		return ENTRIES.validate_json(manifest.read_bytes())
	except ValidationError as error:
		problem = error.errors()[0]
		where = ".".join(str(part) for part in problem["loc"])
		raise SystemExit(f"{manifest} is not the ERP's list of agents: {where}: {problem['msg']}.") from None


def load(manifest: Path, apps_dir: Path) -> CompanyAgents:
	"""Import each entry's module while the entry is the one its keyed toolkits belong to, and serve only what the
	entries name. No agents.json: an AgentOS with no agent."""
	entries = read_manifest(manifest)
	check_entries(entries)
	forget_apps({entry.app for entry in entries})

	if str(apps_dir) in sys.path:
		sys.path.remove(str(apps_dir))

	sys.path.insert(0, str(apps_dir))
	importlib.invalidate_caches()
	company = CompanyAgents([], [], [])

	for entry in entries:
		served, keyed_tools = import_entry(entry)

		for item in served:
			if isinstance(item, Workflow):
				check_steps(item)
				company.workflows.append(item)
			else:
				company.agents.append(item)

			check_own_tools(entry.name, item)

		company.keyed_tools += keyed_tools

	return company


def check_entries(entries: list[ManifestEntry]) -> None:
	"""The rules of the list that the AgentOS needs, which the ERP checks too (docs/erp-app/ai-agents.md)."""
	names: set[str] = set()
	by_key: dict[str, str] = {}

	for entry in entries:
		if entry.name in names:
			raise SystemExit(f"'{entry.name}' is in agents.json twice. Each agent has one entry.")

		names.add(entry.name)
		suffix = key_variable("", entry.name)
		other = by_key.setdefault(suffix, entry.name)

		if other != entry.name:
			raise SystemExit(
				f"'{other}' and '{entry.name}' in agents.json give the same key names (<NAME>{suffix}). Rename one"
				" of them in hub_erp_agents."
			)


def forget_apps(apps: Iterable[str]) -> None:
	"""Drop the apps' modules that an earlier load imported, so each load imports its own files."""
	for name in [name for name in sys.modules if name.split(".")[0] in set(apps)]:
		del sys.modules[name]


def import_entry(entry: ManifestEntry) -> tuple[list[Agent | Workflow], list[AgentKeyTools]]:
	"""Import the entry's module and return what it serves, with the keyed toolkits its import made. With `items`, the
	module's ITEMS workflow, `<name>-items`, lists the inputs of a scheduled run (docs/erp-app/ai-agents.md)."""
	loading = LoadingEntry(entry.name)
	token = LOADING_ENTRY.set(loading)

	try:
		module = importlib.import_module(entry.module)
	finally:
		LOADING_ENTRY.reset(token)

	variable, kind = SERVED[entry.kind]
	served = [served_item(module, entry, variable, kind, entry.name)]

	if entry.items:
		served.append(served_item(module, entry, ITEMS, Workflow, f"{entry.name}{ITEMS_SUFFIX}"))

	return served, loading.keyed_tools


def served_item(
	module: Any, entry: ManifestEntry, variable: str, kind: type, item_id: str
) -> Agent | Workflow:
	"""Return the module's `variable`, which must be an Agno `kind` with the id the ERP calls."""
	item = getattr(module, variable, None)

	if not isinstance(item, kind):
		raise SystemExit(
			f"{entry.module} must set {variable} to an Agno {kind.__name__}: hub_erp_agents lists '{entry.name}' as"
			f" a {entry.kind}{' with items' if variable == ITEMS else ''}."
		)

	if item.id != item_id:
		raise SystemExit(
			f"{variable} of {entry.module} has the id {item.id!r}. Give it the id {item_id!r}: the ERP calls it by"
			" that name."
		)

	return item


def check_steps(workflow: Workflow) -> None:
	"""Refuse a step that Agno would retry and then skip.

	With Agno's defaults a step that fails runs 4 times, is skipped, and the run still ends COMPLETED, so the ERP would
	take a failed run for a good one.
	"""
	for step in each_step(workflow.steps):
		if not isinstance(step, Step):
			raise SystemExit(
				f"The workflow {workflow.id!r} has a step that is not a Step ({type(step).__name__}): Agno would"
				f" retry it and then skip it. Write it as {ONCE}."
			)

		if (
			step.max_retries != 0
			or step.skip_on_failure
			or OnError(step.human_review.on_error) != OnError.fail
		):
			raise SystemExit(
				f"The step {step.name!r} of the workflow {workflow.id!r} must run once and fail the run on an"
				f" error, or Agno retries it, skips it and ends the run COMPLETED. Write it as {ONCE}."
			)


def each_step(steps: Any) -> Iterator[Any]:
	"""Yield each step of a workflow's steps, and the steps inside its groups, branches, loops and nested workflows. A
	workflow whose steps are one function has no step."""
	if isinstance(steps, (Steps, Loop, Parallel, Workflow)):
		yield from each_step(steps.steps)
	elif isinstance(steps, Condition):
		yield from each_step(steps.steps)
		yield from each_step(steps.else_steps or [])
	elif isinstance(steps, Router):
		yield from each_step(steps.choices)
	elif isinstance(steps, list):
		for step in steps:
			yield from each_step(step)
	elif isinstance(steps, Step):
		yield steps
		yield from each_step(steps.workflow.steps if steps.workflow else [])
	elif steps is not None:
		yield steps


def check_own_tools(name: str, served: Agent | Workflow) -> None:
	"""Refuse a keyed toolkit that the import of another entry made: it would send that entry's key."""
	for holder in tool_holders(served):
		for toolkit in holder.tools if isinstance(holder.tools, list) else []:
			if isinstance(toolkit, AgentKeyTools) and toolkit.agent_id not in (None, name):
				raise SystemExit(
					f"{holder.id or holder.name!r} of '{name}' has {toolkit.name} tools that the module of"
					f" '{toolkit.agent_id}' made, so they would send the key of '{toolkit.agent_id}'. Make them in"
					f" the code of '{name}'."
				)


def tool_holders(served: Agent | Team | Workflow) -> Iterator[Agent | Team]:
	"""Yield the agent, or each agent and team that the workflow's steps run, with the members of each team."""
	if isinstance(served, Team):
		yield served

		for member in served.members if isinstance(served.members, list) else []:
			yield from tool_holders(member)
	elif isinstance(served, Agent):
		yield served
	elif isinstance(served, Workflow):
		for step in each_step(served.steps):
			yield from tool_holders(step.agent or step.team)


def give_agent_keys(company: CompanyAgents, environ: Mapping[str, str]) -> None:
	"""Give each keyed toolkit its entry's key, or stop and name each key that is not set."""
	missing = [
		f"{variable} (the agent {agent_id})"
		for agent_id, variable in company.agent_keys()
		if not environ.get(variable, "").strip()
	]

	if missing:
		raise SystemExit(
			f"Not set: {', '.join(missing)}. Each agent sends its own key, which the setup of its service writes."
		)

	for toolkit in company.keyed_tools:
		toolkit.key = environ[key_variable(toolkit.key_name, toolkit.agent_id)].strip()


def with_chat_name(agent: Agent) -> Agent:
	"""Return the agent, which now names each new chat by its first question (`name_chat`)."""
	if name_chat not in (agent.pre_hooks or []):
		agent.pre_hooks = [*(agent.pre_hooks or []), name_chat]

	return agent


def name_chat(run_input: RunInput, session: AgentSession) -> None:
	"""Give a chat with no name the question as the person typed it, as Agno's own chat name. Agno adds the page
	reference to the question it stores, and its chat list shows a chat with no name by that question."""
	question = run_input.input_content

	if not isinstance(question, str) or not question.strip():
		return

	if session.session_data is None:
		session.session_data = {}

	if not session.session_data.get("session_name"):
		session.session_data["session_name"] = question.strip()


def build_agent_os(company: CompanyAgents, db: BaseDb | None, verification_keys: list[str]) -> AgentOS:
	"""Return the Hub's AgentOS with the company's agents, telemetry off, signed in only by a signed run note.

	Agno's own JWT check verifies every call but the public ones with `verification_keys`: the ERP's public key, and the
	Hub program's when it is set. A caller that holds neither private key cannot run an agent. Each agent gets Agno's
	AG-UI route at /ask/<name>/agui, so the ERP's Ask AI chat can talk to any of them. Each intent router gets its
	/workflows/<name>/intent route (docs/agno/intent-router.md). Agno connects every MCP toolkit it finds; a keyed
	toolkit that no entry's import made has no key, so the build stops.
	"""
	agent_os = AgentOS(
		id=AGENT_OS_ID,
		name="Hub AgentOS",
		db=db,
		agents=company.agents,
		workflows=company.workflows,
		interfaces=[
			*(AGUI(agent=with_chat_name(agent), prefix=f"/ask/{agent.id}") for agent in company.agents),
			*intent_interfaces(company.workflows),
		],
		authorization=Authorization(
			verification_keys=verification_keys,
			algorithm=RUN_NOTE_ALGORITHM,
			verify_audience=True,
			audience=AGENT_OS_ID,
		),
		telemetry=False,
	)
	loose = [
		tool.name for tool in agent_os.mcp_tools if isinstance(tool, AgentKeyTools) and tool.agent_id is None
	]

	if loose:
		raise SystemExit(
			f"The {loose[0]} tools were made after the import of the entries' modules, so no entry's key is theirs."
			" Make them when the module imports, as a value of the module."
		)

	return agent_os

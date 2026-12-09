"""The company's agents: the package at /srv/agno/agents (the company's agno/agents/, mounted read-only), its lists
AGENTS, TEAMS and WORKFLOWS, its Ask AI agent ASK_AI, the rule that each agent sends only its own key, and the rules
for a workflow the ERP runs by its id. Read agno-image/README.md.
"""

import importlib.util
import re
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.os import AgentOS
from agno.os.authz import Authorization
from agno.os.interfaces.agui import AGUI
from agno.team import Team
from agno.workflow import Condition, Loop, Parallel, Router, Step, Steps, Workflow
from agno.workflow.types import OnError

from hub_agno import AgentKeyTools

AGENTS_DIR = Path(__file__).resolve().parent.parent / "agents"

AGENT_ID = re.compile(r"[a-z0-9_-]+")
AGENT_OS_ID = "hub-agno"
RUN_NOTE_ALGORITHM = "EdDSA"


@dataclass
class CompanyAgents:
	agents: list[Agent]
	teams: list[Team]
	workflows: list[Workflow]
	keyed_tools: list[AgentKeyTools]
	ask_ai: Agent | None = None

	def agent_keys(self, key_name: str | None = None) -> list[tuple[str, str]]:
		"""Return (agent id, key variable) once for each agent's own key, of key_name or of every key name."""
		pairs = [
			(toolkit.agent_id, key_variable(toolkit.key_name, toolkit.agent_id))
			for toolkit in self.keyed_tools
			if key_name in (None, toolkit.key_name)
		]

		return list(dict.fromkeys(pairs))


def key_variable(key_name: str, agent_id: str) -> str:
	return f"{key_name}_{agent_id.upper().replace('-', '_')}"


def load(directory: Path) -> CompanyAgents:
	"""Import the company's agents package and tie each keyed toolkit to its agent. No package: no agent."""
	init = directory / "__init__.py"

	if not init.is_file():
		return CompanyAgents([], [], [], [])

	for name in [name for name in sys.modules if name == "agents" or name.startswith("agents.")]:
		del sys.modules[name]

	spec = importlib.util.spec_from_file_location("agents", init, submodule_search_locations=[str(directory)])
	package = importlib.util.module_from_spec(spec)
	sys.modules["agents"] = package
	spec.loader.exec_module(package)

	company = CompanyAgents(
		agents=listed(package, "AGENTS", Agent),
		teams=listed(package, "TEAMS", Team),
		workflows=listed(package, "WORKFLOWS", Workflow),
		keyed_tools=[],
		ask_ai=ask_ai_agent(package),
	)
	check_workflows(company.workflows)
	tie_keyed_tools(company)

	return company


def listed(package: Any, name: str, kind: type) -> list:
	items = getattr(package, name, [])

	if not isinstance(items, list) or not all(isinstance(item, kind) for item in items):
		raise SystemExit(f"{name} in agents/__init__.py must be a list of {kind.__name__} (Agno's).")

	return items


def ask_ai_agent(package: Any) -> Agent | None:
	"""Return ASK_AI, which must be one of AGENTS with an id the ERP can name, or None when the company names none."""
	agent = getattr(package, "ASK_AI", None)

	if agent is None:
		return None

	if not isinstance(agent, Agent) or not any(agent is listed for listed in getattr(package, "AGENTS", [])):
		raise SystemExit("ASK_AI in agents/__init__.py must be one of AGENTS (an Agno Agent).")

	if not agent.id or not AGENT_ID.fullmatch(agent.id):
		raise SystemExit(
			f"The Ask AI agent {agent.id or agent.name!r} needs an id of lower-case letters, digits, - and _ only: the"
			" ERP names it in the address of its chat."
		)

	return agent


ONCE = 'Step(..., max_retries=0, human_review=HumanReview(on_error="fail"))'


def check_workflows(workflows: list[Workflow]) -> None:
	"""Refuse a workflow the ERP cannot name, and a step that Agno would retry and then skip.

	With Agno's defaults a step that fails runs 4 times, is skipped, and the run still ends COMPLETED, so the ERP would
	take a failed run for a good one.
	"""
	ids: set[str] = set()

	for workflow in workflows:
		if not workflow.id or not AGENT_ID.fullmatch(workflow.id):
			raise SystemExit(
				f"The workflow {workflow.id or workflow.name!r} needs an id of lower-case letters, digits, - and _ only:"
				" the ERP runs it by that id, written in its code."
			)

		if workflow.id in ids:
			raise SystemExit(f"Two workflows have the id {workflow.id!r}. Give one of them another id.")

		ids.add(workflow.id)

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


def every_agent(agents: list[Agent], teams: list[Team]) -> Iterator[Agent]:
	"""Yield the agents of AGENTS, then the members of TEAMS and of their teams, each one once."""
	seen: set[int] = set()

	def members(team: Team) -> Iterator[Agent]:
		for member in team.members if isinstance(team.members, list) else []:
			if isinstance(member, Team):
				yield from members(member)
			elif isinstance(member, Agent):
				yield member

	for agent in [*agents, *(member for team in teams for member in members(team))]:
		if id(agent) not in seen:
			seen.add(id(agent))
			yield agent


def tie_keyed_tools(company: CompanyAgents) -> None:
	"""Tie each keyed toolkit to the agent that uses it. Refuse what would let one agent send another's key."""
	agent_of_variable: dict[str, Agent] = {}

	for agent in every_agent(company.agents, company.teams):
		toolkits = (
			[tool for tool in agent.tools if isinstance(tool, AgentKeyTools)]
			if isinstance(agent.tools, list)
			else []
		)

		if not toolkits:
			continue

		if not agent.id or not AGENT_ID.fullmatch(agent.id):
			raise SystemExit(
				f"The agent {agent.id or agent.name!r} sends its own key ({toolkits[0].name} tools), so it needs an id"
				" of lower-case letters, digits, - and _ only: the id names its key."
			)

		for toolkit in toolkits:
			variable = key_variable(toolkit.key_name, agent.id)
			other = agent_of_variable.setdefault(variable, agent)

			if other is not agent:
				raise SystemExit(
					f"The agents {other.id!r} and {agent.id!r} give the same key name {variable}."
					" Give one of them another id."
				)

			if toolkit.agent_id not in (None, agent.id):
				raise SystemExit(
					f"One {toolkit.name} toolkit is in the tools of two agents, {toolkit.agent_id!r} and {agent.id!r}."
					" Give each agent its own: it sends its one agent's key."
				)

			if toolkit.agent_id is None:
				toolkit.agent_id = agent.id
				company.keyed_tools.append(toolkit)


def give_agent_keys(company: CompanyAgents, environ: Mapping[str, str]) -> None:
	"""Give each keyed toolkit its agent's key, or stop and name each key that is not set."""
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


def build_agent_os(company: CompanyAgents, db: BaseDb | None, verification_keys: list[str]) -> AgentOS:
	"""Return the Hub's AgentOS with the company's agents, telemetry off, signed in only by the ERP's run note.

	Agno's own JWT check verifies every call but the public ones with `verification_keys`, the ERP's public key: only
	the ERP signs, so a caller that holds no ERP key cannot run an agent. Each agent of AGENTS with an id the ERP can name
	gets Agno's AG-UI route at /ask/<id>/agui, so the ERP's Ask AI chat can talk to any of them. Agno connects every MCP toolkit it finds, also on a team or an agent only a workflow names. Such a
	keyed toolkit has no agent Hub Core tied it to, so no key: the build stops.
	"""
	agent_os = AgentOS(
		id=AGENT_OS_ID,
		name="Hub AgentOS",
		db=db,
		agents=company.agents,
		teams=company.teams,
		workflows=company.workflows,
		interfaces=[
			AGUI(agent=agent, prefix=f"/ask/{agent.id}")
			for agent in company.agents
			if agent.id and AGENT_ID.fullmatch(agent.id)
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
			f"The {loose[0]} tools are on a team, or on an agent that only a step of WORKFLOWS names. List that agent in"
			" AGENTS too (or in a team of TEAMS): the tools send its own key, and the ERP's setup makes its user."
		)

	return agent_os

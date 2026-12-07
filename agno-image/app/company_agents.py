"""The company's agents: the package at /srv/agno/agents (the company's agno/agents/, mounted read-only), its lists
AGENTS, TEAMS and WORKFLOWS, and the ERP key of each agent that uses hub_agno.erp_tools. Read agno-image/README.md.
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
from agno.team import Team
from agno.workflow import Workflow

from hub_agno import ErpTools

AGENTS_DIR = Path(__file__).resolve().parent.parent / "agents"

# The key name and the id rule of Open WebUI's agents.yaml (docs/rust/setup/agent-headers.md): one ERP user per
# agent, so an agent that moves between the two keeps its user, role and key.
ERP_KEY = "ERPNEXT_AGENT_AUTH"
AGENT_ID = re.compile(r"[a-z0-9_-]+")


@dataclass
class CompanyAgents:
	agents: list[Agent]
	teams: list[Team]
	workflows: list[Workflow]
	# Each one tied to its agent (agent_id), in the order of AGENTS and then TEAMS.
	erp_tools: list[ErpTools]

	@property
	def erp_keys(self) -> dict[str, str]:
		"""Return the variable of the ERP key of each agent that uses erp_tools, by agent id."""
		return {toolkit.agent_id: key_variable(toolkit.agent_id) for toolkit in self.erp_tools}


def key_variable(agent_id: str) -> str:
	return f"{ERP_KEY}_{agent_id.upper().replace('-', '_')}"


def load(directory: Path) -> CompanyAgents:
	"""Import the company's agents package and tie each ERP toolkit to its agent. No package: no agent."""
	init = directory / "__init__.py"

	if not init.is_file():
		return CompanyAgents([], [], [], [])

	# Imported as `agents`, so an agent file may import its neighbours (`from agents.tools import ...`).
	spec = importlib.util.spec_from_file_location("agents", init, submodule_search_locations=[str(directory)])
	package = importlib.util.module_from_spec(spec)
	sys.modules["agents"] = package
	spec.loader.exec_module(package)

	company = CompanyAgents(
		agents=listed(package, "AGENTS", Agent),
		teams=listed(package, "TEAMS", Team),
		workflows=listed(package, "WORKFLOWS", Workflow),
		erp_tools=[],
	)
	tie_erp_tools(company)

	return company


def listed(package: Any, name: str, kind: type) -> list:
	items = getattr(package, name, [])

	if not isinstance(items, list) or not all(isinstance(item, kind) for item in items):
		raise SystemExit(f"{name} in agents/__init__.py must be a list of {kind.__name__} (Agno's).")

	return items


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


def tie_erp_tools(company: CompanyAgents) -> None:
	"""Tie each ERP toolkit to the agent that uses it. Refuse what would let one agent sign in as another."""
	agent_of_variable: dict[str, Agent] = {}

	for agent in every_agent(company.agents, company.teams):
		toolkits = (
			[tool for tool in agent.tools if isinstance(tool, ErpTools)]
			if isinstance(agent.tools, list)
			else []
		)

		if not toolkits:
			continue

		if not agent.id or not AGENT_ID.fullmatch(agent.id):
			raise SystemExit(
				f"The agent {agent.id or agent.name!r} uses erp_tools, so it needs an id of lower-case letters, digits,"
				" - and _ only: the id names its ERP user and its key."
			)

		variable = key_variable(agent.id)
		other = agent_of_variable.setdefault(variable, agent)

		if other is not agent:
			raise SystemExit(
				f"The agents {other.id!r} and {agent.id!r} both use erp_tools and give the same key name {variable}."
				" Give one of them another id."
			)

		for toolkit in toolkits:
			if toolkit.agent_id not in (None, agent.id):
				raise SystemExit(
					f"One erp_tools(...) is in the tools of two agents, {toolkit.agent_id!r} and {agent.id!r}."
					" Give each agent its own: it sends its one agent's key."
				)

			if toolkit.agent_id is None:
				toolkit.agent_id = agent.id
				company.erp_tools.append(toolkit)


def give_erp_keys(company: CompanyAgents, environ: Mapping[str, str]) -> None:
	"""Give each ERP toolkit its agent's key, or stop and name each key that is not set."""
	missing = [
		f"{variable} (the agent {agent_id})"
		for agent_id, variable in company.erp_keys.items()
		if not environ.get(variable, "").strip()
	]

	if missing:
		raise SystemExit(
			f"Not set: {', '.join(missing)}. Each agent that uses erp_tools signs in to the ERP with its own key,"
			" which the ERP's setup writes (`just erpnext setup`)."
		)

	for toolkit in company.erp_tools:
		toolkit.key = environ[key_variable(toolkit.agent_id)].strip()


def build_agent_os(company: CompanyAgents, db: BaseDb | None) -> AgentOS:
	"""Return the Hub's AgentOS with the company's agents, telemetry off.

	Agno connects every MCP toolkit it finds, also on a team or an agent only a workflow names. Such an ERP toolkit
	has no agent Hub Core tied it to, so no key: the build stops.
	"""
	agent_os = AgentOS(
		id="hub-agno",
		name="Hub AgentOS",
		db=db,
		agents=company.agents,
		teams=company.teams,
		workflows=company.workflows,
		telemetry=False,
	)

	if any(isinstance(tool, ErpTools) and tool.agent_id is None for tool in agent_os.mcp_tools):
		raise SystemExit(
			"An erp_tools(...) is on a team, or on an agent that is neither in AGENTS nor in a team of TEAMS."
			" Put it on such an agent: it signs in to the ERP as that agent."
		)

	return agent_os

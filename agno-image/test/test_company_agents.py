"""The loader of the company's agents (app/company_agents.py), the agent-keys command and hub_agno's ERP tools.

Each test writes a company agents/ package to a temporary folder. The key names and the id rule are the ones of
Open WebUI's agents.yaml (docs/rust/setup/agent-headers.md).
"""

import io
import sys
import textwrap
from pathlib import Path

import pytest

from app import agent_keys
from app.company_agents import build_agent_os, give_erp_keys, load


@pytest.fixture(autouse=True)
def company_model_settings(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setenv("MODEL_BASE_URL", "http://model.invalid/v1")
	monkeypatch.setenv("MODEL_API_KEY", "model-key")
	monkeypatch.setenv("MODEL_ID", "model")


@pytest.fixture(autouse=True)
def fresh_agents_package() -> None:
	yield

	for name in [name for name in sys.modules if name == "agents" or name.startswith("agents.")]:
		del sys.modules[name]


def write_agents(directory: Path, files: dict[str, str]) -> Path:
	agents = directory / "agents"
	agents.mkdir()

	for name, source in files.items():
		(agents / name).write_text(textwrap.dedent(source))

	return agents


MAIL_DRAFTER = textwrap.dedent("""
	from agno.agent import Agent
	from hub_agno import company_model, erp_tools

	mail_drafter = Agent(
		id="mail-drafter", model=company_model(), tools=[erp_tools(["list_documents", "get_document"])]
	)
""")


def test_agent_keys_lists_each_agent_with_erp_tools_and_its_key(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	agents = write_agents(
		tmp_path,
		{
			"mail_drafter.py": MAIL_DRAFTER,
			"__init__.py": """
				from agno.agent import Agent
				from agno.team import Team
				from agents.mail_drafter import mail_drafter
				from hub_agno import company_model, erp_tools

				writer = Agent(id="writer", model=company_model())
				order_reader = Agent(id="order-reader", model=company_model(), tools=[erp_tools(["get_document"])])
				AGENTS = [mail_drafter, writer]
				TEAMS = [Team(id="desk", model=company_model(), members=[order_reader, mail_drafter])]
			""",
		},
	)

	monkeypatch.setattr(agent_keys, "AGENTS_DIR", agents)

	out = io.StringIO()
	agent_keys.main(["ERPNEXT_AGENT_AUTH"], out)
	agent_keys.main(["OTHER_AUTH"], out)

	assert out.getvalue() == (
		"mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\norder-reader ERPNEXT_AGENT_AUTH_ORDER_READER\n"
	)


def test_no_agents_package_is_an_agentos_with_no_agent(tmp_path: Path) -> None:
	company = load(tmp_path / "agents")

	assert (company.agents, company.teams, company.workflows, company.erp_keys) == ([], [], [], {})


def test_each_erp_toolkit_sends_its_agents_key(tmp_path: Path) -> None:
	company = load(write_agents(tmp_path, {"__init__.py": MAIL_DRAFTER + "AGENTS = [mail_drafter]\n"}))

	give_erp_keys(company, {"ERPNEXT_AGENT_AUTH_MAIL_DRAFTER": "token m-key:m-secret"})

	assert [toolkit.authorization() for toolkit in company.erp_tools] == [
		{"Authorization": "token m-key:m-secret"}
	]


def test_a_missing_key_stops_the_start_and_names_it(tmp_path: Path) -> None:
	company = load(write_agents(tmp_path, {"__init__.py": MAIL_DRAFTER + "AGENTS = [mail_drafter]\n"}))

	with pytest.raises(SystemExit, match="ERPNEXT_AGENT_AUTH_MAIL_DRAFTER \\(the agent mail-drafter\\)"):
		give_erp_keys(company, {"ERPNEXT_AGENT_AUTH_OTHER": "token o-key:o-secret"})


def test_two_agents_that_give_the_same_key_name_are_refused(tmp_path: Path) -> None:
	agents = write_agents(
		tmp_path,
		{
			"__init__.py": MAIL_DRAFTER
			+ 'copy = Agent(id="mail_drafter", model=company_model(), tools=[erp_tools(["get_document"])])\n'
			+ "AGENTS = [mail_drafter, copy]\n",
		},
	)

	with pytest.raises(
		SystemExit, match="'mail-drafter' and 'mail_drafter'.*ERPNEXT_AGENT_AUTH_MAIL_DRAFTER"
	):
		load(agents)


def test_an_erp_agent_with_a_bad_id_is_refused(tmp_path: Path) -> None:
	agents = write_agents(
		tmp_path,
		{
			"__init__.py": """
				from agno.agent import Agent
				from hub_agno import company_model, erp_tools

				AGENTS = [Agent(id="Mail Drafter", model=company_model(), tools=[erp_tools(["get_document"])])]
			""",
		},
	)

	with pytest.raises(SystemExit, match="'Mail Drafter' uses erp_tools"):
		load(agents)


def test_one_erp_toolkit_in_two_agents_is_refused(tmp_path: Path) -> None:
	agents = write_agents(
		tmp_path,
		{
			"__init__.py": """
				from agno.agent import Agent
				from hub_agno import company_model, erp_tools

				erp = erp_tools(["get_document"])
				AGENTS = [Agent(id="a", model=company_model(), tools=[erp]), Agent(id="b", model=company_model(), tools=[erp])]
			""",
		},
	)

	with pytest.raises(SystemExit, match="two agents, 'a' and 'b'"):
		load(agents)


def test_an_erp_toolkit_on_a_team_stops_the_build(tmp_path: Path) -> None:
	company = load(
		write_agents(
			tmp_path,
			{
				"__init__.py": """
					from agno.agent import Agent
					from agno.team import Team
					from hub_agno import company_model, erp_tools

					TEAMS = [
						Team(
							id="desk",
							model=company_model(),
							members=[Agent(id="writer", model=company_model())],
							tools=[erp_tools(["get_document"])],
						)
					]
				""",
			},
		)
	)

	with pytest.raises(SystemExit, match="erp_tools\\(...\\) is on a team"):
		build_agent_os(company, db=None)


def test_company_model_needs_its_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
	monkeypatch.delenv("MODEL_ID")

	with pytest.raises(SystemExit, match="MODEL_ID is not set"):
		load(write_agents(tmp_path, {"__init__.py": MAIL_DRAFTER}))

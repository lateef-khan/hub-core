"""The loader of the company's agents (app/company_agents.py), the agent-keys command and hub_agno's keyed tools.

Each test writes a company agents/ package to a temporary folder. The key names and the id rule are the ones of
Open WebUI's agents.yaml (docs/rust/setup/agent-headers.md).
"""

import io
import textwrap
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import agent_keys
from app.company_agents import build_agent_os, give_agent_keys, load
from hub_agno import erp_tools

THROWAWAY_KEY = (
	Ed25519PrivateKey.generate()
	.public_key()
	.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
	.decode()
)


@pytest.fixture(autouse=True)
def company_model_settings(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setenv("MODEL_BASE_URL", "http://model.invalid/v1")
	monkeypatch.setenv("MODEL_API_KEY", "model-key")
	monkeypatch.setenv("MODEL_ID", "model")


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


def test_agent_keys_lists_each_agent_that_sends_its_own_key_of_that_name(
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
				from hub_agno import AgentKeyTools, company_model, erp_tools

				writer = Agent(id="writer", model=company_model())
				order_reader = Agent(id="order-reader", model=company_model(), tools=[erp_tools(["get_document"])])
				crm = AgentKeyTools(name="crm", url="http://crm.invalid/mcp", key_name="CRM_AGENT_AUTH", tools=["find"])
				lead_finder = Agent(id="lead-finder", model=company_model(), tools=[crm])
				AGENTS = [mail_drafter, writer, lead_finder]
				TEAMS = [Team(id="desk", model=company_model(), members=[order_reader, mail_drafter])]
			""",
		},
	)

	monkeypatch.setattr(agent_keys, "AGENTS_DIR", agents)

	erp, other, every = io.StringIO(), io.StringIO(), io.StringIO()
	agent_keys.main(["ERPNEXT_AGENT_AUTH"], erp)
	agent_keys.main(["OTHER_AUTH"], other)
	agent_keys.main([], every)

	assert erp.getvalue() == (
		"mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\norder-reader ERPNEXT_AGENT_AUTH_ORDER_READER\n"
	)
	assert other.getvalue() == ""
	assert every.getvalue() == (
		"mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\nlead-finder CRM_AGENT_AUTH_LEAD_FINDER\n"
		"order-reader ERPNEXT_AGENT_AUTH_ORDER_READER\n"
	)


def test_no_agents_package_is_an_agentos_with_no_agent(tmp_path: Path) -> None:
	company = load(tmp_path / "agents")

	assert (company.agents, company.teams, company.workflows, company.agent_keys()) == ([], [], [], [])


def test_each_keyed_toolkit_sends_its_agents_key(tmp_path: Path) -> None:
	company = load(write_agents(tmp_path, {"__init__.py": MAIL_DRAFTER + "AGENTS = [mail_drafter]\n"}))

	give_agent_keys(company, {"ERPNEXT_AGENT_AUTH_MAIL_DRAFTER": "token m-key:m-secret"})

	assert [toolkit.authorization() for toolkit in company.keyed_tools] == [
		{"Authorization": "token m-key:m-secret"}
	]


def test_a_missing_key_stops_the_start_and_names_it(tmp_path: Path) -> None:
	company = load(write_agents(tmp_path, {"__init__.py": MAIL_DRAFTER + "AGENTS = [mail_drafter]\n"}))

	with pytest.raises(SystemExit, match="ERPNEXT_AGENT_AUTH_MAIL_DRAFTER \\(the agent mail-drafter\\)"):
		give_agent_keys(company, {"ERPNEXT_AGENT_AUTH_OTHER": "token o-key:o-secret"})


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


def test_an_agent_with_its_own_key_and_a_bad_id_is_refused(tmp_path: Path) -> None:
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

	with pytest.raises(SystemExit, match="'Mail Drafter' sends its own key \\(erp tools\\)"):
		load(agents)


def test_one_keyed_toolkit_in_two_agents_is_refused(tmp_path: Path) -> None:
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


def test_a_keyed_toolkit_on_a_team_stops_the_build(tmp_path: Path) -> None:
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

	with pytest.raises(SystemExit, match="The erp tools are on a team"):
		build_agent_os(company, db=None, verification_keys=[THROWAWAY_KEY])


def workflows(steps: str, workflow_id: str = "mail-flow") -> str:
	"""An agents package with one workflow of these steps, and two step functions."""
	return (
		textwrap.dedent("""
		from agno.workflow import Condition, HumanReview, Loop, Router, Step, StepOutput, Steps, Workflow

		def read(step_input):
			return StepOutput(content="read")

		def send(step_input):
			return StepOutput(content="sent")

		once = dict(max_retries=0, human_review=HumanReview(on_error="fail"))
	""")
		+ f"WORKFLOWS = [Workflow(id={workflow_id!r}, steps={steps})]\n"
	)


def test_a_workflow_whose_steps_run_once_and_fail_the_run_on_an_error_loads(tmp_path: Path) -> None:
	steps = """[
		Step(name="read", executor=read, **once),
		Condition(evaluator=True, steps=[Step(name="send", executor=send, **once)]),
		Loop(max_iterations=2, steps=[Steps(steps=[Step(name="again", executor=read, **once)])]),
		Router(selector=lambda step_input: [], choices=[Step(name="pick", executor=send, **once)]),
	]"""

	company = load(write_agents(tmp_path, {"__init__.py": workflows(steps)}))

	assert [workflow.id for workflow in company.workflows] == ["mail-flow"]


@pytest.mark.parametrize(
	("steps", "message"),
	[
		pytest.param(
			'[Step(name="send", executor=send)]', "'send' of the workflow 'mail-flow'", id="Agno's defaults"
		),
		pytest.param(
			'[Step(name="send", executor=send, max_retries=0)]',
			"'send' of the workflow 'mail-flow'",
			id="a failed step is skipped",
		),
		pytest.param(
			'[Step(name="send", executor=send, skip_on_failure=True, **once)]',
			"'send' of the workflow 'mail-flow'",
			id="skip_on_failure",
		),
		pytest.param(
			'[Condition(evaluator=True, steps=[Step(name="send", executor=send)])]',
			"'send' of the workflow 'mail-flow'",
			id="inside a Condition",
		),
		pytest.param(
			"[send]", "The workflow 'mail-flow' has a step that is not a Step", id="a bare function"
		),
	],
)
def test_a_workflow_step_that_agno_would_retry_and_skip_is_refused(
	tmp_path: Path, steps: str, message: str
) -> None:
	with pytest.raises(SystemExit, match=message):
		load(write_agents(tmp_path, {"__init__.py": workflows(steps)}))


@pytest.mark.parametrize("workflow_id", [None, "Mail Flow"])
def test_a_workflow_the_erp_cannot_name_is_refused(tmp_path: Path, workflow_id: str | None) -> None:
	with pytest.raises(SystemExit, match="needs an id of lower-case letters"):
		load(
			write_agents(
				tmp_path,
				{"__init__.py": workflows('[Step(name="read", executor=read, **once)]', workflow_id)},
			)
		)


def test_two_workflows_with_one_id_are_refused(tmp_path: Path) -> None:
	source = workflows('[Step(name="read", executor=read, **once)]') + "WORKFLOWS = WORKFLOWS * 2\n"

	with pytest.raises(SystemExit, match="Two workflows have the id 'mail-flow'"):
		load(write_agents(tmp_path, {"__init__.py": source}))


def test_a_keyed_agent_that_only_a_workflow_names_stops_the_build_and_says_to_list_it(tmp_path: Path) -> None:
	source = MAIL_DRAFTER + workflows('[Step(name="draft", agent=mail_drafter, **once)]')
	company = load(write_agents(tmp_path, {"__init__.py": source}))

	with pytest.raises(SystemExit, match="only a step of WORKFLOWS names.*List that agent in AGENTS"):
		build_agent_os(company, db=None, verification_keys=[THROWAWAY_KEY])


def test_company_model_needs_its_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
	monkeypatch.delenv("MODEL_ID")

	with pytest.raises(SystemExit, match="MODEL_ID is not set"):
		load(write_agents(tmp_path, {"__init__.py": MAIL_DRAFTER}))


def test_erp_tools_reach_the_stacks_erp_unless_the_setting_moves_it(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.delenv("ERP_MCP_URL", raising=False)

	assert erp_tools(["get_document"]).url == "http://erpnext:8080/api/v2/mcp"

	monkeypatch.setenv("ERP_MCP_URL", "http://erp.example.test/api/v2/mcp")

	assert erp_tools(["get_document"]).url == "http://erp.example.test/api/v2/mcp"

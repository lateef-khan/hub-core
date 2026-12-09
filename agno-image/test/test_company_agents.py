"""The loader of the company's agents (app/company_agents.py), the agent-keys command and hub_agno's keyed tools.

test/agents.json is the list the ERP's export writes (one test fixture with the ERP app's tests), and test/apps/ holds
its packages. Other tests write a list and an app to a temporary folder. The key names are the ones of the ERP's agent
users (docs/erp-app/ai-agent-users.md).
"""

import io
import json
import textwrap
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import agent_keys
from app.company_agents import build_agent_os, give_agent_keys, load
from hub_agno import erp_tools

TEST_DIR = Path(__file__).resolve().parent
MANIFEST = TEST_DIR / "agents.json"
APPS = TEST_DIR / "apps"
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


def entry(name: str, kind: str = "agent", **fields) -> dict:
	return {"name": name, "module": f"acme_custom.agents.{name.replace('-', '_')}", "kind": kind, **fields}


def write_app(directory: Path, entries: list[dict], files: dict[str, str]) -> tuple[Path, Path]:
	"""Write agents.json with these entries of the app acme_custom, and the files of its `agents` package. Returns the
	list and the apps folder."""
	apps = directory / "apps"
	agents = apps / "acme_custom" / "agents"
	agents.mkdir(parents=True)
	(apps / "acme_custom" / "__init__.py").touch()
	(agents / "__init__.py").touch()

	for name, source in files.items():
		(agents / name).write_text(textwrap.dedent(source))

	manifest = directory / "agents.json"
	manifest.write_text(json.dumps([{"app": "acme_custom", **item} for item in entries]))
	return manifest, apps


HELPER = """
	from agno.agent import Agent
	from hub_agno import company_model, erp_tools

	AGENT = Agent(id="helper", model=company_model(), tools=[erp_tools(["get_document"])])
"""


def test_only_the_listed_agent_and_workflow_are_served_and_the_inner_agents_tools_send_the_workflows_key() -> (
	None
):
	company = load(MANIFEST, APPS)

	assert [agent.id for agent in company.agents] == ["test-agent"]
	assert [workflow.id for workflow in company.workflows] == ["test-flow"]
	assert company.agent_keys() == [
		("test-agent", "ERPNEXT_AGENT_AUTH_TEST_AGENT"),
		("test-flow", "ERPNEXT_AGENT_AUTH_TEST_FLOW"),
	]


def test_agent_keys_lists_each_entry_that_sends_its_own_key_of_that_name(
	monkeypatch: pytest.MonkeyPatch,
) -> None:
	monkeypatch.setattr(agent_keys, "MANIFEST", MANIFEST)
	monkeypatch.setattr(agent_keys, "APPS_DIR", APPS)

	erp, other = io.StringIO(), io.StringIO()
	agent_keys.main(["ERPNEXT_AGENT_AUTH"], erp)
	agent_keys.main(["OTHER_AUTH"], other)

	assert erp.getvalue() == (
		"test-agent ERPNEXT_AGENT_AUTH_TEST_AGENT\ntest-flow ERPNEXT_AGENT_AUTH_TEST_FLOW\n"
	)
	assert other.getvalue() == ""


def test_no_list_is_an_agentos_with_no_agent(tmp_path: Path) -> None:
	company = load(tmp_path / "agents.json", tmp_path / "apps")

	assert (company.agents, company.workflows, company.agent_keys()) == ([], [], [])


def test_a_toolkit_of_a_code_step_sends_the_key_of_its_workflow(tmp_path: Path) -> None:
	company = load(
		*write_app(
			tmp_path,
			[entry("drawings", "workflow")],
			{
				"drawings.py": """
					from agno.workflow import HumanReview, Step, StepOutput, Workflow
					from hub_agno import erp_tools

					erp = erp_tools(["exploded_view_drawing"])

					def find_drawing(step_input):
						return StepOutput(content=erp.url)

					WORKFLOW = Workflow(
						id="drawings",
						steps=[Step(name="find", executor=find_drawing, max_retries=0, human_review=HumanReview(on_error="fail"))],
					)
				""",
			},
		)
	)

	assert company.agent_keys() == [("drawings", "ERPNEXT_AGENT_AUTH_DRAWINGS")]


def test_each_keyed_toolkit_sends_its_entrys_key() -> None:
	company = load(MANIFEST, APPS)

	give_agent_keys(
		company,
		{
			"ERPNEXT_AGENT_AUTH_TEST_AGENT": "token a-key:a-secret",
			"ERPNEXT_AGENT_AUTH_TEST_FLOW": "token f-key:f-secret",
		},
	)

	assert [(toolkit.agent_id, toolkit.authorization()) for toolkit in company.keyed_tools] == [
		("test-agent", {"Authorization": "token a-key:a-secret"}),
		("test-flow", {"Authorization": "token f-key:f-secret"}),
	]


def test_a_missing_key_stops_the_start_and_names_it() -> None:
	company = load(MANIFEST, APPS)

	with pytest.raises(
		SystemExit, match="Not set: ERPNEXT_AGENT_AUTH_TEST_FLOW \\(the agent test-flow\\)\\."
	):
		give_agent_keys(company, {"ERPNEXT_AGENT_AUTH_TEST_AGENT": "token a-key:a-secret"})


@pytest.mark.parametrize(
	("entries", "files", "message"),
	[
		pytest.param(
			[entry("mail-drafter"), entry("mail_drafter", module="acme_custom.agents.helper")],
			{"helper.py": HELPER},
			"'mail-drafter' and 'mail_drafter' in agents.json give the same key names \\(<NAME>_MAIL_DRAFTER\\)",
			id="two names that give one key",
		),
		pytest.param(
			[entry("helper"), entry("helper")],
			{"helper.py": HELPER},
			"'helper' is in agents.json twice",
			id="twice",
		),
		pytest.param(
			[entry("helper", schedule="0 * * * *", items=True)],
			{"helper.py": HELPER},
			"acme_custom.agents.helper must set ITEMS to an Agno Workflow: hub_erp_agents lists 'helper' as an? agent"
			" with items",
			id="items with no ITEMS",
		),
		pytest.param(
			[entry("helper", "workflow")],
			{"helper.py": HELPER},
			"acme_custom.agents.helper must set WORKFLOW to an Agno Workflow",
			id="another kind",
		),
		pytest.param(
			[entry("helper", module="acme_custom.agents.renamed")],
			{"renamed.py": HELPER.replace('id="helper"', 'id="renamed"')},
			"AGENT of acme_custom.agents.renamed has the id 'renamed'. Give it the id 'helper'",
			id="an id that is not the name",
		),
		pytest.param(
			[{**entry("helper"), "answer": 42}],
			{"helper.py": HELPER},
			"agents.json is not the ERP's list of agents: 0.answer",
			id="a field the ERP does not write",
		),
	],
)
def test_a_list_or_a_module_the_agentos_cannot_serve_is_refused(
	tmp_path: Path, entries: list[dict], files: dict[str, str], message: str
) -> None:
	with pytest.raises(SystemExit, match=message):
		load(*write_app(tmp_path, entries, files))


def test_an_entry_with_items_serves_its_items_workflow_whose_tools_send_its_key(tmp_path: Path) -> None:
	source = textwrap.dedent(HELPER) + textwrap.dedent("""
		from agno.workflow import HumanReview, Step, StepOutput, Workflow

		erp = erp_tools(["list_documents"])

		def new_emails(step_input):
			return StepOutput(content={"items": []})

		ITEMS = Workflow(
			id="helper-items",
			steps=[Step(name="list", executor=new_emails, max_retries=0, human_review=HumanReview(on_error="fail"))],
		)
	""")

	company = load(
		*write_app(tmp_path, [entry("helper", schedule="*/15 7-17 * * *", items=True)], {"helper.py": source})
	)

	assert [workflow.id for workflow in company.workflows] == ["helper-items"]
	assert company.agent_keys() == [("helper", "ERPNEXT_AGENT_AUTH_HELPER")]
	assert [toolkit.agent_id for toolkit in company.keyed_tools] == ["helper", "helper"]


def test_a_toolkit_another_entrys_module_made_is_refused(tmp_path: Path) -> None:
	writer = """
		from agno.agent import Agent
		from acme_custom.agents.helper import AGENT as helper
		from hub_agno import company_model

		AGENT = Agent(id="writer", model=company_model(), tools=helper.tools)
	"""

	with pytest.raises(
		SystemExit, match="'writer' of 'writer' has erp tools that the module of 'helper' made"
	):
		load(
			*write_app(
				tmp_path, [entry("helper"), entry("writer")], {"helper.py": HELPER, "writer.py": writer}
			)
		)


def test_a_keyed_toolkit_made_after_the_import_stops_the_build() -> None:
	company = load(MANIFEST, APPS)
	company.agents[0].tools.append(erp_tools(["get_document"]))

	with pytest.raises(SystemExit, match="The erp tools were made after the import"):
		build_agent_os(company, db=None, verification_keys=[THROWAWAY_KEY])


def workflow(steps: str) -> dict[str, str]:
	"""The files of an entry `mail-flow`: a workflow of these steps, and two step functions."""
	source = textwrap.dedent("""
		from agno.workflow import Condition, HumanReview, Loop, Router, Step, StepOutput, Steps, Workflow

		def read(step_input):
			return StepOutput(content="read")

		def send(step_input):
			return StepOutput(content="sent")

		once = dict(max_retries=0, human_review=HumanReview(on_error="fail"))
	""")
	return {"mail_flow.py": source + f'WORKFLOW = Workflow(id="mail-flow", steps={steps})\n'}


def test_a_workflow_whose_steps_run_once_and_fail_the_run_on_an_error_loads(tmp_path: Path) -> None:
	steps = """[
		Step(name="read", executor=read, **once),
		Condition(evaluator=True, steps=[Step(name="send", executor=send, **once)]),
		Loop(max_iterations=2, steps=[Steps(steps=[Step(name="again", executor=read, **once)])]),
		Router(selector=lambda step_input: [], choices=[Step(name="pick", executor=send, **once)]),
	]"""

	company = load(*write_app(tmp_path, [entry("mail-flow", "workflow")], workflow(steps)))

	assert [item.id for item in company.workflows] == ["mail-flow"]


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
		load(*write_app(tmp_path, [entry("mail-flow", "workflow")], workflow(steps)))


def test_company_model_needs_its_settings(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.delenv("MODEL_ID")

	with pytest.raises(SystemExit, match="MODEL_ID is not set"):
		load(MANIFEST, APPS)


def test_erp_tools_reach_the_stacks_erp_unless_the_setting_moves_it(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.delenv("ERP_MCP_URL", raising=False)

	assert erp_tools(["get_document"]).url == "http://erpnext:8080/api/v2/mcp"

	monkeypatch.setenv("ERP_MCP_URL", "http://erp.example.test/api/v2/mcp")

	assert erp_tools(["get_document"]).url == "http://erp.example.test/api/v2/mcp"

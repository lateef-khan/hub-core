"""`intent_router`, the call a company's module makes, on acme's folder and the tiny models, with the ERP's MCP
endpoint faked (fake_erp_methods.py). make_models.py gives the scores: "status of my case" has only order_status's key
words, so it scores over its answer_at."""

import asyncio
import copy
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from acme import CASE, FOLDER, MODELS
from agno.db.in_memory import InMemoryDb
from fake_erp_methods import FakeErpMethods

from app.company_agents import check_steps
from hub_agno import RUN_NOTE
from hub_agno.agent_key_tools import LOADING_ENTRY
from hub_agno.intent import intent_router
from hub_agno.intent.erp_methods import ErpMethods
from hub_agno.intent.types.method_error import MethodError
from hub_agno.tools.erp import erp_tools
from hub_agno.types.loading_entry import LoadingEntry

CASE_STATUS = "acme_custom.orders.case_status"
ANSWER = {"found": True, "case": CASE["case"], "status": CASE["status"]}
KEY = "token router-key:router-secret"


@pytest.fixture
def erp(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeErpMethods]:
	fake = FakeErpMethods({CASE_STATUS: ANSWER, "acme_custom.orders.all": [ANSWER]})

	with fake.serve() as url:
		monkeypatch.setenv("ERP_MCP_URL", url)
		yield fake


def keyed_router():
	"""Build the router as the loader imports the entry, then give its toolkit the entry's key, as the AgentOS does."""
	loading = LoadingEntry("intent-router")
	token = LOADING_ENTRY.set(loading)

	try:
		workflow = intent_router("intent-router", FOLDER, MODELS)
	finally:
		LOADING_ENTRY.reset(token)

	for toolkit in loading.keyed_tools:
		toolkit.key = KEY

	return workflow


def test_a_turn_answers_from_the_erp_with_the_entrys_key_and_the_run_note(erp: FakeErpMethods) -> None:
	workflow = keyed_router()
	workflow.db = InMemoryDb()

	async def run() -> dict:
		RUN_NOTE.set("the-note")
		state = {"caller": {"channel": "voice", "phone": "+15550001111"}}
		turn = await workflow.arun(
			input="status of my case 100200-1", session_id="call-1", session_state=copy.deepcopy(state)
		)

		return turn.content

	answer = asyncio.run(run())

	assert answer["text"] == f"Your case {CASE['case']} is {CASE['status']}."
	assert erp.calls == [(CASE_STATUS, {"number": CASE["case"], "phone": "+15550001111", "last_name": None})]
	assert set(erp.headers) == {(KEY, "the-note")}


def test_the_loader_takes_the_routers_steps(erp: FakeErpMethods) -> None:
	workflow = keyed_router()

	check_steps(workflow)

	assert workflow.id == "intent-router"


def test_a_folder_that_fails_its_check_stops_the_import_and_names_the_problem(tmp_path: Path) -> None:
	folder = tmp_path / "acme"
	shutil.copytree(FOLDER, folder)
	(folder / "templates/parts.j2").unlink()

	with pytest.raises(SystemExit, match="intent 'parts' has no template parts.j2"):
		intent_router("intent-router", folder, MODELS)


def test_missing_models_stop_the_import_and_name_the_folder(tmp_path: Path) -> None:
	with pytest.raises(
		SystemExit, match=f"{tmp_path / 'intent'} has no model.onnx, tokenizer.json, head.json"
	):
		intent_router("intent-router", FOLDER, tmp_path)


def erp_methods() -> ErpMethods:
	toolkit = erp_tools(["call_method"])
	toolkit.key = KEY

	return ErpMethods(toolkit, seconds=2)


def test_a_method_that_answers_a_list_is_the_methods_error(erp: FakeErpMethods) -> None:
	with pytest.raises(MethodError, match="acme_custom.orders.all did not answer a JSON object"):
		asyncio.run(erp_methods()("acme_custom.orders.all", {}))


def test_a_refused_method_is_the_methods_error_with_the_erps_words(erp: FakeErpMethods) -> None:
	with pytest.raises(MethodError, match="acme_custom.orders.secret: call_method: .*is not whitelisted"):
		asyncio.run(erp_methods()("acme_custom.orders.secret", {}))


def test_an_erp_that_does_not_answer_is_the_methods_error(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setenv("ERP_MCP_URL", "http://127.0.0.1:9/api/v2/mcp")

	with pytest.raises(MethodError, match=f"^{CASE_STATUS}: "):
		asyncio.run(erp_methods()(CASE_STATUS, {}))

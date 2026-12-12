"""The check of a router folder: acme's folder passes, and each broken copy of it names its problem.
`python -m app.intent_check` runs the check and prints each problem."""

import shutil
from pathlib import Path

import pytest
from acme import FOLDER, MODELS

from app import intent_check
from hub_agno.intent.check import problems
from hub_agno.intent.types.folder_problems import FolderProblems
from hub_agno.intent.types.router_folder import RouterFolder
from hub_agno.intent.types.router_models import RouterModels


@pytest.fixture
def copy(tmp_path: Path) -> Path:
	return shutil.copytree(FOLDER, tmp_path / "acme")


def edit(path: Path, old: str, new: str) -> None:
	text = path.read_text()
	assert old in text
	path.write_text(text.replace(old, new))


def test_acmes_folder_and_models_pass(capsys: pytest.CaptureFixture) -> None:
	assert intent_check.main([str(FOLDER), "--models", str(MODELS)]) == 0
	assert capsys.readouterr().out == f"{FOLDER}: 0 problems.\n"


def test_a_model_label_and_an_intent_that_do_not_match(copy: Path) -> None:
	edit(copy / "intents.yaml", "  sales:\n", "  buy:\n")
	(copy / "templates/sales.j2").rename(copy / "templates/buy.j2")

	assert problems(RouterFolder.read(copy), RouterModels.load(MODELS)) == [
		"the model has the label 'sales', but intents.yaml has no such intent",
		"intents.yaml has the intent 'buy', but the model has no such label",
	]


def test_a_router_that_asks_yes_or_no_needs_the_yes_no_model(tmp_path: Path) -> None:
	shutil.copytree(MODELS / "intent", tmp_path / "intent")

	assert problems(RouterFolder.read(FOLDER), RouterModels.load(tmp_path)) == [
		(
			"office_hours or ask_from is set, so the router may ask yes or no; there is no yes_no model with the labels"
			" yes and no"
		)
	]


def test_missing_templates_and_values_nothing_gives(copy: Path) -> None:
	(copy / "templates/did_you_mean.j2").unlink()
	(copy / "templates/ask_last_name.j2").unlink()
	(copy / "templates/closed_ask.j2").unlink()
	(copy / "templates/sales.j2").write_text("Our {{ team }} team will call you.")
	(copy / "templates/service_repair.text.j2").write_text("Our {{ department }} team {% if %}")
	(copy / "templates/no_match_transfer.j2").write_text("Call {{ topic }}.")

	assert problems(RouterFolder.read(copy)) == [
		"invoice, order_status, parts, service_repair may ask 'did you mean'; there is no did_you_mean.j2",
		"office_hours is set, so a transfer may ask first; there is no closed_ask.j2",
		"template no_match_transfer.j2 uses 'topic', but no fact, slot or method gives it",
		"intent 'invoice' passes slot.last_name to its method, which may ask for it; there is no ask_last_name.j2",
		(
			"intent 'order_status' passes slot.last_name to its method, which may ask for it; there is no"
			" ask_last_name.j2"
		),
		"template sales.j2 uses 'team', but no fact, slot or method gives it",
		"template service_repair.text.j2 does not parse: Expected an expression, got 'end of statement block' (line 1)",
	]


def test_topics_name_docs_methods_and_tools_the_agent_has(copy: Path) -> None:
	edit(copy / "intents.yaml", "docs: [orders]", "docs: [orders, refunds]")
	edit(
		copy / "intents.yaml",
		"methods: [acme_custom.parts.part_price,",
		"methods: [acme_custom.secret.salaries,",
	)
	edit(copy / "docs/orders/index.md", "A service", "---\ntools: [search, end_call]\n---\nA service")

	assert problems(RouterFolder.read(copy)) == [
		"topic 'orders' names the doc 'refunds', but the docs tree has no such doc",
		(
			"topic 'service' names the method 'acme_custom.secret.salaries'; no intent calls it and agent_methods has"
			" no such method"
		),
		(
			"a turn with no intent gives the agent the doc orders, which names the tool 'end_call'; the turn's tools are"
			" search, transfer"
		),
		"intent 'invoice' gives the agent the doc orders, which names the tool 'search'; the turn's tools are transfer",
		(
			"intent 'invoice' gives the agent the doc orders, which names the tool 'end_call'; the turn's tools are"
			" transfer"
		),
		(
			"intent 'order_status' gives the agent the doc orders, which names the tool 'search'; the turn's tools are"
			" transfer"
		),
		(
			"intent 'order_status' gives the agent the doc orders, which names the tool 'end_call'; the turn's tools are"
			" transfer"
		),
		"the doc orders names the tool 'end_call'; the agent's tools are search, transfer",
	]


def test_a_turn_over_the_size_limit(copy: Path) -> None:
	(copy / "docs/service/manual.md").write_text("word " * 6000)
	fix = "every agent turn would slow down. Give it fewer topics, split a topic, or add an intent so fewer calls fall back"

	assert problems(RouterFolder.read(copy)) == [
		f"a turn with no intent gives the agent 6075 words of docs, over 6000: {fix}",
		f"intent 'parts' gives the agent 6054 words of docs, over 6000: {fix}",
		f"intent 'service_repair' gives the agent 6054 words of docs, over 6000: {fix}",
	]


def test_an_intents_own_settings_that_do_not_fit(copy: Path) -> None:
	edit(copy / "intents.yaml", "check: acme_custom.orders.is_case", "check: acme_custom.orders.all_cases")
	edit(copy / "intents.yaml", "    topic: an invoice\n", "")
	edit(
		copy / "intents.yaml",
		"    answer_at: 0.5\n  talk_to_person",
		"    answer_at: 0.4\n    signals: [x]\n  talk_to_person",
	)

	assert problems(RouterFolder.read(copy)) == [
		"intent 'invoice' has ask_from but no topic for did_you_mean.j2",
		(
			"intent 'order_status': the slot 'order_no' checks with 'acme_custom.orders.all_cases'; no intent calls it"
			" and agent_methods has no such method"
		),
		"intent 'sales': prefetch_at is above answer_at",
		"intent 'sales' has the signal 'x', but no slot of that name",
		"intent 'sales' has signals but no ask_from: a signal asks 'did you mean'",
	]


def test_a_folder_that_cannot_be_read_names_each_part(copy: Path) -> None:
	(copy / "prompt.md").unlink()
	shutil.rmtree(copy / "docs")

	with pytest.raises(FolderProblems) as error:
		RouterFolder.read(copy)

	assert error.value.problems == ["there is no prompt.md", "there is no docs/"]


def test_the_command_prints_each_problem_of_a_bad_intents_file(
	copy: Path, capsys: pytest.CaptureFixture
) -> None:
	edit(copy / "intents.yaml", "  sales:\n", "  sales:\n    answer_after: 0.9\n")
	edit(copy / "intents.yaml", "\\b(\\d{7})\\b", "\\d{7}")
	(copy / "facts.yaml").write_text("phone: [1, 2]\n")

	assert intent_check.main([str(copy)]) == 1

	out = capsys.readouterr()
	assert out.err.splitlines() == [
		(
			f"{copy}: intents.yaml: intents.invoice.slots.invoice_no.pattern: Value error, '\\\\d{{7}}' has 0 groups; a"
			" slot's regex has exactly one"
		),
		f"{copy}: intents.yaml: intents.sales.answer_after: Extra inputs are not permitted",
		f"{copy}: facts.yaml: phone.str: Input should be a valid string",
		f"{copy}: facts.yaml: phone.int: Input should be a valid integer",
		f"{copy}: facts.yaml: phone.float: Input should be a valid number",
	]
	assert out.out == f"{copy}: 5 problems (models not checked).\n"

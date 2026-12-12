"""Each intent's thresholds from its held-out sentences: the lowest score of the grid (0.50 to 0.95) at which
at least 5 answers are 90 % right answers it, and 60 % right fetches early. `python -m app.intent_thresholds`
scores the held-out sentences with the router's own classifier and writes the thresholds into intents.yaml, and
changes no other line of it."""

import shutil
from pathlib import Path

import pytest
import yaml
from acme import FOLDER, MODELS

from app import intent_thresholds
from hub_agno.intent.thresholds import thresholds
from hub_agno.intent.types.thresholds import Thresholds

THRESHOLD_KEYS = {"prefetch_at", "answer_at", "ask_from"}


def test_an_intent_answers_from_the_lowest_score_that_is_right_often_enough() -> None:
	results = [("sales", "sales", 0.97)] * 9 + [("parts", "sales", 0.62), ("parts", "sales", 0.71)]

	assert thresholds(results) == {"sales": Thresholds(prefetch_at=0.5, answer_at=0.65)}


def test_an_intent_never_right_enough_to_answer_still_fetches_early() -> None:
	results = [("invoice", "invoice", 0.98)] * 4 + [("sales", "invoice", 0.99)] * 2

	assert thresholds(results) == {"invoice": Thresholds(prefetch_at=0.5, answer_at=0.99)}


def test_an_intent_with_under_five_answers_has_no_evidence() -> None:
	results = [("sales", "sales", 0.99)] * 4

	assert thresholds(results) == {"sales": Thresholds(prefetch_at=0.99, answer_at=0.99)}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
	copy = shutil.copytree(FOLDER, tmp_path / "acme")
	text = (copy / "intents.yaml").read_text()
	(copy / "intents.yaml").write_text("# Acme's intents. A person reviews each change.\n" + text)

	return copy


def held_out(path: Path, rows: list[tuple[str, str]]) -> Path:
	path.write_text("".join(f'{{"text": "{text}", "label": "{label}"}}\n' for text, label in rows))

	return path


def other_lines(text: str) -> list[str]:
	return [line for line in text.splitlines() if line.split(":")[0].strip() not in THRESHOLD_KEYS]


def test_the_thresholds_go_into_intents_yaml(folder: Path, tmp_path: Path) -> None:
	before = (folder / "intents.yaml").read_text()
	rows = [("I want to buy one", "sales")] * 5
	rows += [("where is my case", "order_status")] * 5 + [("case case belt", "parts")]
	rows += [("hello", "other")]

	code = intent_thresholds.main(
		[str(folder), str(MODELS / "intent"), str(held_out(tmp_path / "held_out.jsonl", rows)), "--write"]
	)
	text = (folder / "intents.yaml").read_text()
	intents = yaml.safe_load(text)["intents"]

	assert code == 0
	assert other_lines(text) == other_lines(before)
	assert (intents["sales"]["prefetch_at"], intents["sales"]["answer_at"]) == (0.5, 0.5)
	assert [intents["order_status"][key] for key in ("prefetch_at", "answer_at", "ask_from")] == [
		0.5,
		0.99,
		0.5,
	]
	assert [intents["parts"][key] for key in ("prefetch_at", "answer_at", "ask_from")] == [0.99, 0.99, 0.94]

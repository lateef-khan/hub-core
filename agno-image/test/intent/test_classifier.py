"""The ONNX classifier on the tiny test models. make_models.py gives the expected scores: a sentence whose key words
are all one label's gets 1 / (1 + (n - 1) * e^-10) of n labels, and each other label e^-10 times that."""

import math
from pathlib import Path

import pytest
from acme import MODELS

from hub_agno.intent.classifier import Classifier


def test_a_sentence_gets_its_key_words_label_and_every_label_ranked() -> None:
	score = Classifier(MODELS / "intent")("Where is my CASE")
	best = 1 / (1 + 6 * math.exp(-10))

	assert (score.label, score.ranked[0][0]) == ("order_status", "order_status")
	assert score.score == pytest.approx(best)
	assert [chance for _, chance in score.ranked[1:]] == pytest.approx([best * math.exp(-10)] * 6)


def test_the_yes_no_model_reads_yes_and_no() -> None:
	classifier = Classifier(MODELS / "yes_no")

	assert classifier.labels == ["yes", "no", "other"]
	assert (classifier("sure thing").label, classifier("nope").label) == ("yes", "no")


def test_a_model_folder_with_a_missing_file_is_named(tmp_path: Path) -> None:
	(tmp_path / "head.json").write_text((MODELS / "intent/head.json").read_text())

	with pytest.raises(FileNotFoundError, match=f"^{tmp_path} has no model.onnx, tokenizer.json$"):
		Classifier(tmp_path)

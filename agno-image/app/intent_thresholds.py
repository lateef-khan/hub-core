"""`python -m app.intent_thresholds <folder> <model> <held_out.jsonl> [--write]`: score the sentences the model was
not trained on with the router's own classifier, print the accuracy and each intent's thresholds, and with `--write`
put them into the folder's intents.yaml, keeping its comments and order. A person reviews the change in the PR.

An intent with `answer_at: null` never answers from its template; a person chose that, so only its prefetch_at
changes.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError
from ruamel.yaml import YAML

from app.types.example import Example
from hub_agno.intent.classifier import Classifier
from hub_agno.intent.thresholds import NEVER, thresholds
from hub_agno.intent.types.intent_config import IntentConfig
from hub_agno.intent.types.thresholds import Thresholds


def read_examples(path: Path) -> list[Example]:
	"""Return each line of a JSONL examples file; raise ValueError naming the first line that is not an example."""
	examples = []

	for number, line in enumerate(path.read_text().splitlines(), start=1):
		if not line.strip():
			continue

		try:
			examples.append(Example.model_validate_json(line))
		except ValidationError as error:
			raise ValueError(
				f"{path}:{number} is not a {{text, label}} line: {error.errors()[0]['msg']}"
			) from error

	return examples


def main(argv: Sequence[str]) -> int:
	parser = argparse.ArgumentParser(prog="python -m app.intent_thresholds")
	parser.add_argument("folder", type=Path, help="the intent router's folder, with intents.yaml")
	parser.add_argument(
		"model", type=Path, help="the intent model's folder: model.onnx, tokenizer.json, head.json"
	)
	parser.add_argument("held_out", type=Path, help="the JSONL of sentences the model was not trained on")
	parser.add_argument("--write", action="store_true", help="write the thresholds into intents.yaml")
	arguments = parser.parse_args(argv)

	yaml = YAML()
	yaml.preserve_quotes = True
	yaml.width = 4096
	yaml.indent(mapping=2, sequence=4, offset=2)
	intents_file = arguments.folder / "intents.yaml"
	document = yaml.load(intents_file)
	IntentConfig.model_validate(document)

	classifier = Classifier(arguments.model)
	examples = read_examples(arguments.held_out)
	scores = [classifier(example.text) for example in examples]
	results = [
		(example.label, score.label, score.score) for example, score in zip(examples, scores, strict=True)
	]
	right = sum(true == label for true, label, _ in results)
	print(f"accuracy {right}/{len(results)} ({right / len(results):.1%}) on {arguments.held_out}")

	found = thresholds(results)

	for name, intent in document["intents"].items():
		picked = found.get(name, Thresholds(NEVER, NEVER))
		intent["prefetch_at"] = picked.prefetch_at
		line = f"  {name:20} prefetch_at {picked.prefetch_at:.2f}"

		if intent.get("answer_at", 0.9) is None:
			print(f"{line}  answer_at null, kept")
			continue

		intent["answer_at"] = picked.answer_at
		line += f"  answer_at {picked.answer_at:.2f}"

		if intent.get("ask_from") is not None:
			intent["ask_from"] = picked.ask_from()
			line += f"  ask_from {picked.ask_from():.2f}"

		print(
			line
			if picked.answer_at < NEVER
			else f"{line}  (too few right answers: its turns go to the agent)"
		)

	IntentConfig.model_validate(document)

	if arguments.write:
		yaml.dump(document, intents_file)
		print(f"wrote {intents_file}")

	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))

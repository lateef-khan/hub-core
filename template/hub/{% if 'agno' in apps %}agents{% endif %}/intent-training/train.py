"""Train an intent model from a person's labelled examples, in the training image, with no network.

`python train.py <examples.jsonl> <out> [--iterations N] [--held-out <file.jsonl>]`. Each examples line is
`{"text": ..., "label": ...}`. A quarter of each label's lines (seeded) is held back in `<out>/held_out.jsonl`, or the
lines of `--held-out`, so two models can be compared on the same sentences. SetFit tunes the sentence body on the
rest, a logistic-regression head is fitted on its normalised vectors, and the body is exported to ONNX. `<out>` gets
the three files the router's classifier reads: model.onnx, tokenizer.json and head.json.
"""

import argparse
import json
import random
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import onnxruntime
import torch
from datasets import Dataset
from sentence_transformers import SentenceTransformer
from setfit import SetFitModel, Trainer, TrainingArguments
from sklearn.linear_model import LogisticRegression
from tokenizers import Tokenizer

BASE = Path("/srv/training/base")
INPUTS = ("input_ids", "attention_mask", "token_type_ids")
SEED = 11
MIN_TO_SPLIT = 4
MATCH = 1e-4


def read_examples(path: Path) -> list[dict[str, str]]:
	"""Return each `{text, label}` line of path; exit naming the first line that is not one."""
	rows = []

	for number, line in enumerate(path.read_text().splitlines(), start=1):
		if not line.strip():
			continue

		row = json.loads(line)

		if (
			not isinstance(row, dict)
			or not isinstance(row.get("text"), str)
			or not isinstance(row.get("label"), str)
		):
			sys.exit(f"{path}:{number} is not a {{text, label}} line of two strings")

		rows.append({"text": row["text"], "label": row["label"]})

	return rows


def split(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
	"""Hold back a quarter of each label's lines; a label with fewer than MIN_TO_SPLIT lines is all trained on."""
	shuffle = random.Random(SEED).shuffle
	by_label = defaultdict(list)

	for row in rows:
		by_label[row["label"]].append(row)

	train, held_out = [], []

	for label in sorted(by_label):
		lines = list(by_label[label])
		shuffle(lines)
		count = len(lines) // 4 if len(lines) >= MIN_TO_SPLIT else 0
		held_out += lines[:count]
		train += lines[count:]

	return train, held_out


def head(vectors: np.ndarray, targets: list[int], labels: list[str]) -> dict[str, list]:
	"""Fit the head and return it as head.json holds it: one row of weights and one bias per label. Two labels give
	one row, so each gets half of it with opposite signs: their softmax is the same chance."""
	fitted = LogisticRegression(max_iter=3000, C=10.0).fit(vectors, targets)
	weights, bias = fitted.coef_, fitted.intercept_

	if len(labels) == 2:
		weights, bias = np.vstack([-weights / 2, weights / 2]), np.concatenate([-bias / 2, bias / 2])

	return {"labels": labels, "coef": weights.tolist(), "bias": bias.tolist()}


class Body(torch.nn.Module):
	"""The sentence body as ONNX takes it: the three token inputs in, each token's vector out."""

	def __init__(self, encoder: torch.nn.Module) -> None:
		super().__init__()
		self.encoder = encoder

	def forward(
		self, input_ids: torch.Tensor, attention_mask: torch.Tensor, token_type_ids: torch.Tensor
	) -> torch.Tensor:
		return self.encoder(
			input_ids=input_ids, attention_mask=attention_mask, token_type_ids=token_type_ids
		).last_hidden_state


def export(body: SentenceTransformer, out: Path) -> None:
	"""Write the body as model.onnx and its tokenizer as tokenizer.json, with no padding and no truncation set: the
	classifier truncates."""
	tokenizer = Tokenizer.from_str(body.tokenizer.backend_tokenizer.to_str())
	tokenizer.no_padding()
	tokenizer.no_truncation()
	tokenizer.save(str(out / "tokenizer.json"))

	sample = body.tokenizer(["hello there"], return_tensors="pt")

	with torch.no_grad():
		torch.onnx.export(
			Body(body[0].auto_model.eval()),
			tuple(sample[name] for name in INPUTS),
			str(out / "model.onnx"),
			input_names=list(INPUTS),
			output_names=["last_hidden_state"],
			dynamic_axes={name: {0: "batch", 1: "tokens"} for name in (*INPUTS, "last_hidden_state")},
			opset_version=17,
			dynamo=False,
		)


def onnx_vector(session: onnxruntime.InferenceSession, tokenizer: Tokenizer, text: str) -> np.ndarray:
	"""Return a sentence's vector as the router's classifier makes it: one sentence, mean-pooled, normalised."""
	encoding = tokenizer.encode(text)
	feed = {
		"input_ids": np.array([encoding.ids], dtype=np.int64),
		"attention_mask": np.array([encoding.attention_mask], dtype=np.int64),
		"token_type_ids": np.array([encoding.type_ids], dtype=np.int64),
	}
	vector = session.run(None, feed)[0][0].mean(0)

	return vector / np.linalg.norm(vector)


def main(argv: list[str]) -> None:
	parser = argparse.ArgumentParser(prog="train.py")
	parser.add_argument("examples", type=Path)
	parser.add_argument("out", type=Path)
	parser.add_argument(
		"--iterations", type=int, default=10, help="SetFit's pairs per sentence; 1 is a smoke run"
	)
	parser.add_argument("--held-out", type=Path, help="hold back exactly these lines, by text")
	arguments = parser.parse_args(argv)

	rows = read_examples(arguments.examples)

	if arguments.held_out:
		held_texts = {row["text"] for row in read_examples(arguments.held_out)}
		train = [row for row in rows if row["text"] not in held_texts]
		held_out = [row for row in rows if row["text"] in held_texts]
	else:
		train, held_out = split(rows)

	labels = sorted({row["label"] for row in rows})

	if len(labels) < 2:
		sys.exit(f"{arguments.examples} has {len(labels)} label; a model needs two or more")

	arguments.out.mkdir(parents=True, exist_ok=True)
	(arguments.out / "held_out.jsonl").write_text("".join(json.dumps(row) + "\n" for row in held_out))
	texts = [row["text"] for row in train]
	targets = [labels.index(row["label"]) for row in train]
	print(f"{len(train)} lines to train on, {len(held_out)} held out, labels {', '.join(labels)}")

	model = SetFitModel.from_pretrained(str(BASE), device="cpu")

	with tempfile.TemporaryDirectory() as checkpoints:
		settings = TrainingArguments(
			output_dir=checkpoints,
			batch_size=32,
			num_epochs=1,
			num_iterations=arguments.iterations,
			seed=SEED,
		)
		Trainer(
			model=model, args=settings, train_dataset=Dataset.from_dict({"text": texts, "label": targets})
		).train()

	body = model.model_body
	vectors = body.encode(texts, normalize_embeddings=True)
	(arguments.out / "head.json").write_text(json.dumps(head(vectors, targets, labels)) + "\n")
	export(body, arguments.out)

	session = onnxruntime.InferenceSession(str(arguments.out / "model.onnx"))
	tokenizer = Tokenizer.from_file(str(arguments.out / "tokenizer.json"))
	checked = texts[:8]
	exported = np.stack([onnx_vector(session, tokenizer, text) for text in checked])

	if not np.allclose(exported, vectors[: len(checked)], atol=MATCH):
		sys.exit("the ONNX body does not give the trained body's vectors")

	print(f"wrote model.onnx, tokenizer.json, head.json and held_out.jsonl to {arguments.out}")


if __name__ == "__main__":
	main(sys.argv[1:])

"""A SetFit model run with ONNX Runtime and `tokenizers`, so the image needs no torch.

A model folder holds model.onnx (the sentence body), tokenizer.json and head.json (`{labels, coef, bias}`, the
logistic-regression head), as the company's training writes them.
"""

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from hub_agno.intent.types.score import Score

FILES = ("model.onnx", "tokenizer.json", "head.json")
MAX_TOKENS = 256
YES = "yes"
NO = "no"


class Classifier:
	"""Score one sentence: tokenise, run the body, mean-pool, normalise, then the head and a softmax."""

	def __init__(self, model_dir: Path, threads: int = 2) -> None:
		if missing := [name for name in FILES if not (model_dir / name).is_file()]:
			raise FileNotFoundError(f"{model_dir} has no {', '.join(missing)}")

		head = json.loads((model_dir / "head.json").read_text())
		self.labels: list[str] = list(head["labels"])
		self.weights = np.array(head["coef"], dtype=np.float32)
		self.bias = np.array(head["bias"], dtype=np.float32)

		if self.weights.shape[0] != len(self.labels) or self.bias.shape != (len(self.labels),):
			raise ValueError(
				f"{model_dir / 'head.json'} does not have one row of coef and one bias for each label"
			)

		self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
		self.tokenizer.enable_truncation(MAX_TOKENS)
		options = ort.SessionOptions()
		options.intra_op_num_threads = threads
		self.session = ort.InferenceSession(str(model_dir / "model.onnx"), options)

	def __call__(self, text: str) -> Score:
		logits = self.weights @ self.embed(text) + self.bias
		chances = np.exp(logits - logits.max())
		chances /= chances.sum()
		ranked = tuple((self.labels[index], float(chances[index])) for index in np.argsort(-chances))

		return Score(ranked[0][0], ranked[0][1], ranked)

	def embed(self, text: str) -> np.ndarray:
		encoding = self.tokenizer.encode(text)
		feed = {
			"input_ids": np.array([encoding.ids], dtype=np.int64),
			"attention_mask": np.array([encoding.attention_mask], dtype=np.int64),
			"token_type_ids": np.array([encoding.type_ids], dtype=np.int64),
		}
		vector = self.session.run(None, feed)[0][0].mean(0)

		return vector / np.linalg.norm(vector)

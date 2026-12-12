"""Write the two tiny models of the intent tests, in the files the training writes: model.onnx, tokenizer.json and
head.json. Run it with a Python that has `onnx` and `tokenizers`: `python make_models.py`.

Each key word's vector is its label's axis, and any other word is [UNK], whose vector is zero. So a sentence whose
key words are all one label's pools to that label's axis. The head is 10 on the diagonal with no bias, so of n labels
that label gets 1 / (1 + (n - 1) * e^-10), and each other label e^-10 times that.
"""

import json
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper
from tokenizers import Tokenizer, models, normalizers, pre_tokenizers

HERE = Path(__file__).parent
KEY_WORDS = {
	"intent": {
		"order_status": ["case", "status"],
		"service_repair": ["repair", "broken"],
		"parts": ["belt", "part"],
		"invoice": ["invoice"],
		"sales": ["buy"],
		"talk_to_person": ["someone", "person"],
		"other": ["weather", "hello"],
	},
	"yes_no": {"yes": ["yes", "sure"], "no": ["no", "nope"], "other": ["what"]},
}


def write(folder: Path, words_of: dict[str, list[str]]) -> None:
	folder.mkdir(exist_ok=True)
	labels = list(words_of)
	key_words = [word for words in words_of.values() for word in words]
	vocab = {"[UNK]": 0} | {word: index for index, word in enumerate(key_words, start=1)}

	table = np.zeros((len(vocab), len(labels)), dtype=np.float32)

	for axis, words in enumerate(words_of.values()):
		for word in words:
			table[vocab[word], axis] = 1.0

	tokenizer = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
	tokenizer.normalizer = normalizers.Lowercase()
	tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
	tokenizer.save(str(folder / "tokenizer.json"))

	inputs = [
		helper.make_tensor_value_info(name, TensorProto.INT64, [1, "tokens"])
		for name in ("input_ids", "attention_mask", "token_type_ids")
	]
	output = helper.make_tensor_value_info("last_hidden_state", TensorProto.FLOAT, [1, "tokens", len(labels)])
	graph = helper.make_graph(
		[helper.make_node("Gather", ["table", "input_ids"], ["last_hidden_state"])],
		"body",
		inputs,
		[output],
		initializer=[numpy_helper.from_array(table, "table")],
	)
	model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
	model.ir_version = 8
	onnx.checker.check_model(model)
	onnx.save(model, str(folder / "model.onnx"))

	head = {"labels": labels, "coef": (10 * np.eye(len(labels))).tolist(), "bias": [0.0] * len(labels)}
	(folder / "head.json").write_text(json.dumps(head) + "\n")


if __name__ == "__main__":
	for name, words_of in KEY_WORDS.items():
		write(HERE / name, words_of)

"""The company's docs tree. The agent holds its turn's docs in its prompt, so one model call answers with no doc
reads.

A doc is a `.md` file, maybe with a YAML head between two `---` lines; the agent gets the body. Its id is its path
from the tree's root without `.md`, and a folder's `index.md` has the folder's id. The head's `tools:` names the
tools the doc tells the agent to call.
"""

from pathlib import Path

import yaml

from hub_agno.intent.types.doc import Doc

HEAD = "---\n"


def read_doc(root: Path, path: Path) -> Doc:
	"""Read one doc; a head that is not YAML, or whose `tools` is not a list of names, raises ValueError."""
	relative = path.relative_to(root).with_suffix("")
	doc_id = relative.parent.as_posix() if relative.name == "index" else relative.as_posix()
	text = path.read_text()

	if not (text.startswith(HEAD) and "\n---" in text[len(HEAD) :]):
		return Doc(doc_id, text.strip())

	head, body = text[len(HEAD) :].split("\n---", 1)

	try:
		fields = yaml.safe_load(head) or {}
	except yaml.YAMLError as error:
		raise ValueError(f"the doc {doc_id} has a head that is not YAML: {error}") from error

	tools = (fields.get("tools") or []) if isinstance(fields, dict) else None

	if not isinstance(tools, list) or not all(isinstance(tool, str) for tool in tools):
		raise ValueError(f"the doc {doc_id} has a head whose tools is not a list of names")

	return Doc(doc_id, body.strip(), tuple(tools))


class DocsTree:
	def __init__(self, root: Path) -> None:
		root = root.resolve()
		paths = [path for path in sorted(root.rglob("*.md")) if path.resolve().is_relative_to(root)]
		self.docs = [read_doc(root, path) for path in paths]

	def under(self, ids: list[str] | None = None) -> list[Doc]:
		"""Return the docs under `ids`: a folder's id brings every doc under it; None brings every doc."""
		if ids is None:
			return list(self.docs)

		return [
			doc
			for doc in self.docs
			if any(doc.id == wanted or doc.id.startswith(f"{wanted}/") for wanted in ids)
		]

	def exists(self, doc_id: str) -> bool:
		return bool(self.under([doc_id]))

	def bundle(self, ids: list[str] | None = None) -> str:
		"""Return the docs under `ids`, each after a line `=== DOC <id> ===`, for the agent's prompt."""
		return "\n\n".join(f"=== DOC {doc.id} ===\n{doc.body}" for doc in self.under(ids))

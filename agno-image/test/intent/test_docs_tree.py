"""The docs tree the agent holds in its prompt: a doc's id is its path without `.md`, and a folder's index.md has
the folder's id."""

from pathlib import Path

import pytest

from hub_agno.intent.docs_tree import DocsTree


def write(path: Path, text: str) -> None:
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(text)


def test_the_agent_holds_each_doc_by_its_id_without_its_head(tmp_path: Path) -> None:
	root = tmp_path / "docs"
	write(root / "service/index.md", "---\ndescription: Service\n---\nHow service works.\n")
	write(
		root / "service/warranty.md", "---\ndescription: Warranty\ntools: [search]\n---\nFrames: lifetime.\n"
	)
	write(tmp_path / "outside.md", "Secret.\n")
	tree = DocsTree(root)

	assert (
		tree.bundle()
		== "=== DOC service ===\nHow service works.\n\n=== DOC service/warranty ===\nFrames: lifetime."
	)
	assert tree.bundle(["service/warranty"]) == "=== DOC service/warranty ===\nFrames: lifetime."
	assert tree.bundle(["serv"]) == ""
	assert [doc.tools for doc in tree.under()] == [(), ("search",)]
	assert (tree.exists("service"), tree.exists("service/warranty")) == (True, True)
	assert (tree.exists("service/nope"), tree.exists("../outside")) == (False, False)


def test_a_head_whose_tools_is_not_a_list_is_refused(tmp_path: Path) -> None:
	write(tmp_path / "calls.md", "---\ntools: transfer\n---\nGreet the caller.\n")

	with pytest.raises(ValueError, match="^the doc calls has a head whose tools is not a list of names$"):
		DocsTree(tmp_path)

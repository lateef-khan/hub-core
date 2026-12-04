#!/usr/bin/env python3
"""Check the doc trees: each doc the branch adds or changes is short enough, and no doc is an orphan.

The Claude Code docs hook runs this after each doc edit (.claude/hooks/docs-check.py). The rules it checks are
in docs/CLAUDE.md.

The doc trees are docs/ and the shared conventions, template/hub/conventions/. Each has its own root index.md.

Length: a doc in a doc tree that the branch adds or changes may hold at most --limit words (whitespace
separated, so a link or a code word is one word). "Changed" comes from git, as in sonar-new-code.py: the
docs in `git diff <merge-base of the base and HEAD>`, uncommitted edits and new untracked files included,
so a fix round sees its own fix. A doc the branch does not touch is not measured, so a long doc is split
the next time someone edits it. A doc that is only moved, with its word count the same, is not a change:
fixing its links does not make the mover split it.

Orphans: every doc in a doc tree has a link from its parent index.md. The parent of `a/b.md` is
`a/index.md`; the parent of `a/index.md` is the index.md one folder up. A tree's own index.md is its root.
A CLAUDE.md is instructions, not a doc, so it needs no link.

Each problem prints as `path: what is wrong`. Exit 1 means at least one problem.

Run it by hand from the repository root:
    scripts/docs-check.py [--base origin/main] [--limit 1000]
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

TREES = (PurePosixPath("docs"), PurePosixPath("template/hub/conventions"))
ROOT_INDEXES = {tree / "index.md" for tree in TREES}
LINK = re.compile(r"\]\(<?([^)\s>#]+)")


def git(*args):
	return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def all_docs():
	files = git(
		"ls-files",
		"-z",
		"--cached",
		"--others",
		"--exclude-standard",
		"--",
		*(f"{tree}/*.md" for tree in TREES),
	).split("\0")
	return sorted(
		PurePosixPath(f) for f in files if f and Path(f).is_file() and PurePosixPath(f).name != "CLAUDE.md"
	)


def in_a_tree(path):
	return any(PurePosixPath(path).is_relative_to(tree) for tree in TREES)


def words(text):
	return len(text.split())


def changed_docs(merge_base):
	"""The docs the branch added or changed, with a move whose word count is the same left out."""
	changed = set()
	# The whole tree, not only docs/: a doc moved in from another folder is a move only when git sees both paths.
	for line in git("diff", "--name-status", "-M", merge_base).splitlines():
		status, *paths = line.split("\t")
		path = paths[-1]
		if status.startswith("D") or not in_a_tree(path):
			continue

		if status.startswith("R"):
			before = git("show", f"{merge_base}:{paths[0]}")
			if words(before) == words(read(path)):
				continue

		changed.add(path)

	for path in git("ls-files", "-z", "--others", "--exclude-standard", "--", *map(str, TREES)).split("\0"):
		if path:
			changed.add(path)

	return sorted(
		PurePosixPath(p) for p in changed if p.endswith(".md") and PurePosixPath(p).name != "CLAUDE.md"
	)


def read(path):
	with open(path, encoding="utf-8") as file:
		return file.read()


def too_long(merge_base, limit):
	problems = []
	for doc in changed_docs(merge_base):
		count = words(read(doc))
		if count > limit:
			problems.append(f"{doc}: {count} words, over the limit of {limit}; split it (docs/CLAUDE.md)")

	return problems


def parent_index(doc):
	if doc.name == "index.md":
		return doc.parent.parent / "index.md"

	return doc.parent / "index.md"


def links_from(index):
	"""The files an index's markdown links point at, as repository paths."""
	targets = set()
	for target in LINK.findall(read(index)):
		if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("/"):
			continue

		parts = []
		for part in (index.parent / target).parts:
			if part == "..":
				parts.pop()
			elif part != ".":
				parts.append(part)

		targets.add(PurePosixPath(*parts))

	return targets


def orphans(docs):
	problems = []
	for doc in docs:
		if doc in ROOT_INDEXES:
			continue

		parent = parent_index(doc)
		if parent not in docs or doc not in links_from(parent):
			problems.append(f"{doc}: no link from {parent}; add a line for it there (docs/CLAUDE.md)")

	return problems


def main():
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("--base", default="origin/main")
	parser.add_argument("--limit", type=int, default=1000)
	args = parser.parse_args()

	problems = orphans(all_docs())

	try:
		merge_base = git("merge-base", args.base, "HEAD").strip()
	except subprocess.CalledProcessError:
		print(
			f"docs-check: WARNING, no merge base with {args.base}; the length check is skipped.",
			file=sys.stderr,
		)
	else:
		problems += too_long(merge_base, args.limit)

	for problem in problems:
		print(problem)

	if problems:
		return 1

	print("docs-check: passed.")
	return 0


if __name__ == "__main__":
	sys.exit(main())

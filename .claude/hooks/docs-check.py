#!/usr/bin/env python3
"""Claude Code PostToolUse hook: check the docs right after Claude edits one (.claude/settings.json).

Claude Code sends the event as JSON on stdin. When the edited file is a .md under docs/, or a README.md or
CLAUDE.md anywhere, the hook runs the docs checks of docs/CLAUDE.md on the file's repository:
- scripts/docs-check.py: length (a doc the branch adds or changes holds at most 1,000 words) and orphans
  (every doc has a link from its parent index.md);
- lychee, offline: every local link and #anchor in docs/, GLOSSARY.md and every README.md and CLAUDE.md. It
  checks the whole set, not only the edited file, because an edit can break a link that points at it. One
  run takes about a second.

Exit 2 puts the problems on stderr, which Claude Code shows to Claude so it fixes them at once. Exit 0 with
no output for any other file or when all is well. The branch's base is DOCS_CHECK_BASE (default origin/main).
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CHECK = Path(__file__).resolve().parents[2] / "scripts/docs-check.py"
WORD_LIMIT = "1000"

# The pinned official image, so nothing is installed by hand; a lychee on the PATH is used without Docker.
LYCHEE_IMAGE = (
	"lycheeverse/lychee:0.24.2@sha256:e2d19e57cf6ab037026f20b8e449a1f30d9d7f81eef4194763aab2eab20bd28d"
)
LYCHEE_ARGS = ["--offline", "--include-fragments", "--no-progress", "--"]
LINKED_FILES = [
	"docs/*.md",
	"GLOSSARY.md",
	"*README.md",
	"*CLAUDE.md",
	":!.claude/**",
	":!**/node_modules/**",
]


def edited_file(event):
	path = (event.get("tool_input") or {}).get("file_path")
	return Path(path) if path else None


def is_doc(repo, file):
	try:
		relative = file.relative_to(repo)
	except ValueError:
		return False

	if relative.name in ("README.md", "CLAUDE.md"):
		return True

	return relative.suffix == ".md" and relative.parts[0] == "docs"


def repo_of(file):
	result = subprocess.run(
		["git", "-C", str(file.parent), "rev-parse", "--show-toplevel"], capture_output=True, text=True
	)
	return Path(result.stdout.strip()).resolve() if result.returncode == 0 else None


def length_and_orphans(repo):
	base = os.environ.get("DOCS_CHECK_BASE", "origin/main")
	result = subprocess.run(
		[sys.executable, str(CHECK), "--base", base, "--limit", WORD_LIMIT],
		cwd=repo,
		capture_output=True,
		text=True,
	)
	return [] if result.returncode == 0 else [result.stdout.strip() or result.stderr.strip()]


def broken_links(repo):
	listed = subprocess.run(
		["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *LINKED_FILES],
		cwd=repo,
		capture_output=True,
		text=True,
	).stdout.split("\0")
	files = sorted({f for f in listed if f and (repo / f).is_file()})

	if shutil.which("docker"):
		command = ["docker", "run", "--rm", "-v", f"{repo}:/input:ro", "-w", "/input", LYCHEE_IMAGE]
	elif shutil.which("lychee"):
		command = ["lychee"]
	else:
		return [
			f"the docs link check cannot run: it needs Docker (it runs {LYCHEE_IMAGE}) or lychee on the PATH."
		]

	result = subprocess.run([*command, *LYCHEE_ARGS, *files], cwd=repo, capture_output=True, text=True)
	if result.returncode == 0:
		return []

	return [(result.stdout + result.stderr).strip()]


def main():
	event = json.load(sys.stdin)
	file = edited_file(event)
	if file is None:
		return 0

	file = (Path(event.get("cwd", ".")) / file).resolve()
	repo = repo_of(file)
	if repo is None or not is_doc(repo, file):
		return 0

	problems = length_and_orphans(repo) + broken_links(repo)
	if not problems:
		return 0

	print(f"The docs check found problems after the edit of {file.relative_to(repo)}.", file=sys.stderr)
	print("Fix them now; docs/CLAUDE.md says how.\n", file=sys.stderr)
	print("\n\n".join(problems), file=sys.stderr)
	return 2


if __name__ == "__main__":
	sys.exit(main())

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

# A lychee on the PATH is used first; the pinned official image is the fallback when Docker can run.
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


NO_LINK_CHECK = (
	"Note: the docs link check could not run on this machine. This is not a problem in the docs, so do not "
	"change them for it. It needs lychee on the PATH, or a Docker that can run the lychee image. To install "
	"lychee, run 'cargo install lychee', download a release binary from "
	"https://github.com/lycheeverse/lychee/releases, or install the distro package."
)


def lychee_command(repo):
	if shutil.which("lychee"):
		return ["lychee"]

	if shutil.which("docker") and subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
		return ["docker", "run", "--rm", "-v", f"{repo}:/input:ro", "-w", "/input", LYCHEE_IMAGE]

	return None


def broken_links(repo):
	command = lychee_command(repo)
	if command is None:
		return [], ""

	listed = subprocess.run(
		["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *LINKED_FILES],
		cwd=repo,
		capture_output=True,
		text=True,
	).stdout.split("\0")
	files = sorted({f for f in listed if f and (repo / f).is_file()})

	result = subprocess.run([*command, *LYCHEE_ARGS, *files], cwd=repo, capture_output=True, text=True)
	output = (result.stdout + result.stderr).strip()
	if result.returncode == 0:
		return [], None

	# lychee exits 2 when links are broken; any other failure is the tool or Docker, not the docs.
	if result.returncode != 2:
		return [], output

	return [output], None


def main():
	event = json.load(sys.stdin)
	file = edited_file(event)
	if file is None:
		return 0

	file = (Path(event.get("cwd", ".")) / file).resolve()
	repo = repo_of(file)
	if repo is None or not is_doc(repo, file):
		return 0

	links, cannot_run = broken_links(repo)
	problems = length_and_orphans(repo) + links
	if not problems and cannot_run is None:
		return 0

	if problems:
		print(f"The docs check found problems after the edit of {file.relative_to(repo)}.", file=sys.stderr)
		print("Fix them now; docs/CLAUDE.md says how.\n", file=sys.stderr)
		print("\n\n".join(problems), file=sys.stderr)

	if cannot_run is not None:
		print(("\n" if problems else "") + NO_LINK_CHECK, file=sys.stderr)

	if cannot_run:
		print(f"\nThe link check tool said:\n{cannot_run}", file=sys.stderr)

	return 2


if __name__ == "__main__":
	sys.exit(main())

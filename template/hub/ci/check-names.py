#!/usr/bin/env python3
"""Fail when new text names the ERP or the framework by product name where the naming rule says no.

The rule and its kept cases are in hub/conventions/naming.md (Hub Core: template/hub/conventions/naming.md).
This script is the check, so no reader has to find the names by eye.

What it reads:
- With no --text: each line the branch adds since the merge base with --base (default origin/main),
  uncommitted edits and new files included, and the branch's commit messages. Text the branch does not
  touch is not read, so old text fails only when someone edits its line.
- With --text FILE (or - for stdin): that one text, read as Markdown. CI uses it for a PR title and body.

A name passes when it is part of code or a path (`X-Frappe-CSRF-Token`, `apps/frappe/`), in a code span
or a fenced code block, in a web link, followed by a version ("ERPNext v16.50"), part of a kept product
or screen name (KEPT_PHRASES), or on a line that holds `names-ok: <reason>`. In Markdown, plain text and
commit messages, a name in double quotes passes too. In code it does not, because a message a person
sees is a quoted string.

Each problem prints as `path:line: <the name>; write ...`. Exit 1 means at least one problem.

    hub/ci/check-names.py [--base origin/main]
    hub/ci/check-names.py --text pr.md
"""

import argparse
import os
import re
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path

NAME = re.compile(r"(?<![\w/.-])(ERPNext|Frappe)(?![\w/-]|\.\w)")
SAY = {"ERPNext": "the ERP", "Frappe": "the framework"}

VERSION = re.compile(r"\s+v?\d")
URL = re.compile(r"\w+://\S+")
CODE_SPAN = re.compile(r"(`+)(?!`).*?(?<!`)\1")
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
MARKER = "names-ok:"

KEPT_PHRASES = ("Frappe Support", "Sent via ERPNext", "Built on Frappe", "Frappe Helpdesk", "Frappe Cloud")

PROSE = {".md", ".txt", ".rst"}
CODE = {
	*(".py", ".js", ".mjs", ".cjs", ".ts", ".vue", ".html", ".jinja"),
	*(".rs", ".sh", ".just", ".yml", ".yaml", ".toml", ".rb"),
}

# Files that must name the products: the rule's own page, this check and its test, and the upstream
# skills (installed in .claude/skills/, or shipped in the kit at hub/skills/), which we never edit.
SKIPPED = (
	".claude/skills/*",
	"*hub/skills/*",
	"*/node_modules/*",
	"*conventions/naming.md",
	"*ci/check-names.py",
	"tests/ops-kit/test_check_names.py",
)


def git(*args):
	return subprocess.run(
		["git", "-c", "core.quotePath=false", *args],
		capture_output=True,
		text=True,
		check=True,
		env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"},
	).stdout


def spans(pattern, line):
	return [match.span() for match in pattern.finditer(line)]


def kept(line, start, end, prose):
	if MARKER in line or VERSION.match(line, end):
		return True

	covered = spans(CODE_SPAN, line) + spans(URL, line) + (spans(QUOTED, line) if prose else [])
	if any(a <= start and end <= b for a, b in covered):
		return True

	for phrase in KEPT_PHRASES:
		for match in re.finditer(re.escape(phrase), line):
			if match.start() <= start and end <= match.end():
				return True

	return False


def problems_in(label, lines, wanted, prose):
	"""The problems on the wanted line numbers (1-based) of one text; None means every line."""
	problems = []
	fenced = False
	for number, line in enumerate(lines, 1):
		in_fence = fenced
		if prose and FENCE.match(line):
			fenced = not fenced
			in_fence = True

		if in_fence or (wanted is not None and number not in wanted):
			continue

		for match in NAME.finditer(line):
			if not kept(line, match.start(), match.end(), prose):
				name = match.group(1)
				problems.append(
					f'{label}:{number}: {name}; write "{SAY[name]}" ({naming_page()}): {line.strip()}'
				)

	return problems


def naming_page():
	own = Path("template/hub/conventions/naming.md")
	return str(own) if own.is_file() else "hub/conventions/naming.md"


def checked(path):
	suffix = Path(path).suffix
	if suffix not in PROSE and suffix not in CODE:
		return False

	return not any(fnmatch(path, pattern) for pattern in SKIPPED)


def added_lines(merge_base, paths):
	"""The line numbers a file has that the merge base does not. For a moved file, paths is (old, new)."""
	wanted = set()
	for line in git("diff", "-U0", "--no-color", "--no-ext-diff", "-M", merge_base, "--", *paths).splitlines():
		hunk = re.match(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", line)
		if hunk:
			first, count = int(hunk.group(1)), int(hunk.group(2) or 1)
			wanted.update(range(first, first + count))

	return wanted


def changed_files(merge_base):
	"""Each file the branch adds, edits or moves since the merge base: its path now, and the paths to diff."""
	fields = git("diff", "--name-status", "-z", "--diff-filter=AMR", "-M", merge_base).split("\0")
	files = {}
	while len(fields) > 1:
		status = fields.pop(0)
		paths = (fields.pop(0), fields.pop(0)) if status.startswith("R") else (fields.pop(0),)
		files[paths[-1]] = paths

	return files


def read(path):
	with open(path, encoding="utf-8", errors="replace") as file:
		return file.read().splitlines()


def branch_problems(base):
	os.chdir(git("rev-parse", "--show-toplevel").strip())
	try:
		merge_base = git("merge-base", base, "HEAD").strip()
	except subprocess.CalledProcessError:
		print(f"check-names: WARNING, no merge base with {base}; nothing checked.", file=sys.stderr)
		return []

	problems = []
	changed = changed_files(merge_base)
	new = git("ls-files", "-z", "--others", "--exclude-standard").split("\0")
	for path in sorted(set(changed) - {p for p in new if p}):
		if checked(path) and Path(path).is_file():
			added = added_lines(merge_base, changed[path])
			problems += problems_in(path, read(path), added, Path(path).suffix in PROSE)

	for path in sorted(p for p in new if p):
		if checked(path) and Path(path).is_file():
			problems += problems_in(path, read(path), None, Path(path).suffix in PROSE)

	log = git("log", "--no-merges", "--format=%h%x00%B%x00", f"{merge_base}..HEAD").split("\0")
	for sha, message in zip(log[0::2], log[1::2]):
		problems += problems_in(f"commit {sha.strip()}", message.splitlines(), None, True)

	return problems


def main():
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("--base", default="origin/main")
	parser.add_argument("--text", help="check this one text (a PR title and body); - reads stdin")
	args = parser.parse_args()

	if args.text:
		text = sys.stdin.read() if args.text == "-" else Path(args.text).read_text(encoding="utf-8")
		problems = problems_in(args.text if args.text != "-" else "text", text.splitlines(), None, True)
	else:
		problems = branch_problems(args.base)

	for problem in problems:
		print(problem)

	if problems:
		return 1

	print("check-names: passed.")
	return 0


if __name__ == "__main__":
	sys.exit(main())

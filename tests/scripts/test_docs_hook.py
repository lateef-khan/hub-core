"""Run the docs hook (.claude/hooks/docs-check.py) the way Claude Code runs it after an edit.

Claude Code sends the PostToolUse JSON on stdin. Exit 2 shows stderr to Claude, exit 0 with no output says
nothing (Claude Code hooks docs, "PostToolUse"). The doc rules come from docs/CLAUDE.md.

Run: python3 -m unittest discover -s tests/scripts
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[2] / ".claude/hooks/docs-check.py"
HAS_LYCHEE = bool(shutil.which("lychee"))


class DocsHook(unittest.TestCase):
	def setUp(self):
		self.repo = Path(tempfile.mkdtemp(prefix="docs-hook-test."))
		self.addCleanup(shutil.rmtree, self.repo)

		self.git("init", "-q", "-b", "main")
		self.write("docs/index.md", "[ERP](erp/index.md)\n")
		self.write("docs/erp/index.md", "[Shop](shop.md)\n")
		self.write("docs/erp/shop.md", "The shop.\n")
		self.write("app/code.py", "x = 1\n")
		self.git("add", "-A")
		self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
		self.git("checkout", "-q", "-b", "work")

	def git(self, *args):
		subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

	def write(self, path, text):
		file = self.repo / path
		file.parent.mkdir(parents=True, exist_ok=True)
		file.write_text(text)

	def edit(self, path, tool="Edit", env=None):
		event = {
			"hook_event_name": "PostToolUse",
			"cwd": str(self.repo),
			"tool_name": tool,
			"tool_input": {"file_path": str(self.repo / path)},
		}
		return subprocess.run(
			[str(HOOK)],
			input=json.dumps(event),
			capture_output=True,
			text=True,
			env={**os.environ, "DOCS_CHECK_BASE": "main", **(env or {})},
		)

	def test_an_edit_outside_the_docs_says_nothing(self):
		self.write("app/code.py", "x = 2\n")

		result = self.edit("app/code.py")

		self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

	@unittest.skipUnless(HAS_LYCHEE, "needs lychee on the PATH")
	def test_a_good_doc_edit_says_nothing(self):
		self.write("docs/erp/shop.md", "The shop, now longer.\n")

		result = self.edit("docs/erp/shop.md")

		self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

	@unittest.skipUnless(HAS_LYCHEE, "needs lychee on the PATH")
	def test_a_new_doc_with_no_index_line_is_shown_to_claude(self):
		self.write("docs/erp/ship.md", "The ship queue.\n")

		result = self.edit("docs/erp/ship.md", tool="Write")

		self.assertEqual(result.returncode, 2)
		self.assertIn("docs/erp/ship.md: no link from docs/erp/index.md", result.stderr)

	@unittest.skipUnless(HAS_LYCHEE, "needs lychee on the PATH")
	def test_a_doc_over_the_word_limit_is_shown_to_claude(self):
		self.write("docs/erp/shop.md", "word " * 1001)

		result = self.edit("docs/erp/shop.md")

		self.assertEqual(result.returncode, 2)
		self.assertIn("docs/erp/shop.md: 1001 words, over the limit of 1000", result.stderr)

	@unittest.skipUnless(HAS_LYCHEE, "needs lychee on the PATH")
	def test_a_broken_link_in_a_shared_conventions_page_is_shown_to_claude(self):
		self.write("template/hub/conventions/index.md", "[Names](naming.md)\n")
		self.write("template/hub/conventions/naming.md", "[Gone](gone.md)\n")

		result = self.edit("template/hub/conventions/naming.md", tool="Write")

		self.assertEqual(result.returncode, 2)
		self.assertIn("gone.md", result.stderr)

	@unittest.skipUnless(HAS_LYCHEE, "needs lychee on the PATH")
	def test_a_broken_link_in_a_readme_is_shown_to_claude(self):
		self.write("app/README.md", "[Gone](../docs/erp/gone.md)\n")

		result = self.edit("app/README.md", tool="MultiEdit")

		self.assertEqual(result.returncode, 2)
		self.assertIn("gone.md", result.stderr)

	def test_when_the_link_check_tool_cannot_run_it_says_so_with_the_tool_text(self):
		self.write("docs/erp/shop.md", "The shop, now longer.\n")

		cases = {
			"no lychee": (None, None, None),
			"lychee fails": (
				"lychee",
				"echo 'Error: bad lychee.toml' >&2\nexit 1\n",
				"Error: bad lychee.toml",
			),
		}

		for case, (tool_name, script, tool_text) in cases.items():
			with self.subTest(case=case):
				bin_dir = Path(tempfile.mkdtemp(prefix="docs-hook-bin."))
				self.addCleanup(shutil.rmtree, bin_dir)

				for tool in ("git", "python3", "env"):
					(bin_dir / tool).symlink_to(shutil.which(tool))

				if tool_name:
					fake = bin_dir / tool_name
					fake.write_text("#!/bin/sh\n" + script)
					fake.chmod(0o755)

				result = self.edit("docs/erp/shop.md", env={"PATH": str(bin_dir)})

				self.assertEqual(result.returncode, 2)
				self.assertIn("the docs link check could not run", result.stderr)
				self.assertIn("cargo install lychee", result.stderr)
				self.assertNotIn("found problems", result.stderr)
				if tool_text:
					self.assertIn(tool_text, result.stderr)


if __name__ == "__main__":
	unittest.main()

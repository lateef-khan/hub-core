"""Run scripts/docs-check.py on a small git repository with a main branch and a work branch.

The expected results come from the rules in docs/CLAUDE.md: a doc the branch adds or changes may hold
at most the word limit, a doc the branch does not touch is not measured, a move alone is not a change,
and every doc under docs/ or template/hub/conventions/ has a link from its parent index.md.

Run: python3 -m unittest discover -s tests/scripts
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/docs-check.py"
LIMIT = 5
SHORT = "one two three\n"
LONG = "one two three four five six seven\n"


class DocsCheck(unittest.TestCase):
	def setUp(self):
		self.repo = Path(tempfile.mkdtemp(prefix="docs-check-test."))
		self.addCleanup(shutil.rmtree, self.repo)

		self.git("init", "-q", "-b", "main")
		self.write("docs/index.md", "[ERP](erp/index.md)\n")
		self.write("docs/erp/index.md", "[Shop](shop.md)\n")
		self.write("docs/erp/shop.md", LONG)
		self.commit("base")
		self.git("checkout", "-q", "-b", "work")

	def git(self, *args):
		subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

	def write(self, path, text):
		file = self.repo / path
		file.parent.mkdir(parents=True, exist_ok=True)
		file.write_text(text)

	def commit(self, message):
		self.git("add", "-A")
		self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", message)

	def check(self):
		return subprocess.run(
			["python3", str(SCRIPT), "--base", "main", "--limit", str(LIMIT)],
			cwd=self.repo,
			capture_output=True,
			text=True,
		)

	def test_a_long_doc_the_branch_does_not_touch_passes(self):
		self.write("docs/erp/index.md", "[Shop](shop.md) and more\n")

		result = self.check()

		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

	def test_a_long_doc_the_branch_adds_fails_and_is_named(self):
		self.write("docs/erp/index.md", "[Shop](shop.md) [Ship](ship.md)\n")
		self.write("docs/erp/ship.md", LONG)

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("docs/erp/ship.md: 7 words", result.stdout)
		self.assertNotIn("docs/erp/shop.md", result.stdout)

	def test_a_long_doc_the_branch_edits_fails(self):
		self.write("docs/erp/shop.md", LONG + "eight\n")

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("docs/erp/shop.md: 8 words", result.stdout)

	def test_a_long_doc_the_branch_only_moves_passes(self):
		self.git("mv", "docs/erp", "docs/erp-app")
		self.write("docs/index.md", "[ERP](erp-app/index.md)\n")

		result = self.check()

		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

	def test_a_long_doc_moved_into_docs_from_an_app_folder_passes(self):
		self.write("app/docs/guide.md", LONG)
		self.git("checkout", "-q", "main")
		self.commit("app doc")
		self.git("checkout", "-q", "work")
		self.git("rebase", "-q", "main")
		self.git("mv", "app/docs/guide.md", "docs/erp/guide.md")
		self.write("docs/erp/index.md", "[Shop](shop.md) [Guide](guide.md)\n")

		result = self.check()

		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

	def test_an_uncommitted_new_doc_counts(self):
		self.write("docs/erp/index.md", "[Shop](shop.md) [Ship](ship.md)\n")
		self.write("docs/erp/ship.md", LONG)
		self.commit("ship")
		self.write("docs/erp/new.md", LONG)
		self.write("docs/erp/index.md", "[Shop](shop.md) [Ship](ship.md) [New](new.md)\n")

		result = self.check()

		self.assertIn("docs/erp/ship.md: 7 words", result.stdout)
		self.assertIn("docs/erp/new.md: 7 words", result.stdout)

	def test_a_doc_its_parent_index_does_not_link_fails(self):
		self.write("docs/erp/ship.md", SHORT)

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("docs/erp/ship.md: no link from docs/erp/index.md", result.stdout)

	def test_a_topic_folder_its_parent_index_does_not_link_fails(self):
		self.write("docs/erp/service/index.md", "[RMA](rma.md)\n")
		self.write("docs/erp/service/rma.md", SHORT)

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("docs/erp/service/index.md: no link from docs/erp/index.md", result.stdout)

	def test_a_folder_with_no_index_fails(self):
		self.write("docs/erp/index.md", "[Shop](shop.md) [RMA](service/rma.md)\n")
		self.write("docs/erp/service/rma.md", SHORT)

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("docs/erp/service/rma.md: no link from docs/erp/service/index.md", result.stdout)

	def test_a_topic_folder_split_from_a_long_doc_passes(self):
		self.git("rm", "-q", "docs/erp/shop.md")
		self.write("docs/erp/index.md", "[Shop](shop/index.md)\n")
		self.write("docs/erp/shop/index.md", "[Cart](cart.md) and [Checkout](checkout.md#pay)\n")
		self.write("docs/erp/shop/cart.md", SHORT)
		self.write("docs/erp/shop/checkout.md", SHORT)

		result = self.check()

		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

	def test_the_shared_conventions_are_their_own_tree(self):
		self.write("template/hub/conventions/index.md", "[Names](naming.md)\n")
		self.write("template/hub/conventions/naming.md", SHORT)

		result = self.check()

		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

	def test_a_long_or_unlinked_conventions_page_fails(self):
		self.write("template/hub/conventions/index.md", "[Names](naming.md)\n")
		self.write("template/hub/conventions/naming.md", LONG)
		self.write("template/hub/conventions/taste.md", SHORT)

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("template/hub/conventions/naming.md: 7 words", result.stdout)
		self.assertIn(
			"template/hub/conventions/taste.md: no link from template/hub/conventions/index.md", result.stdout
		)


if __name__ == "__main__":
	unittest.main()

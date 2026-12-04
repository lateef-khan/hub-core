"""Run template/hub/ci/check-names.py on a small git repository with a main branch and a work branch.

The expected results come from the rule and its kept cases in template/hub/conventions/naming.md.

Run: python3 -m unittest discover -s tests/ops-kit -p 'test_*.py'
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "template/hub/ci/check-names.py"
ROLES = "ERPNext gives each user a role.\nA role holds rights.\nEach right opens one page.\nA page shows one list.\n"


class CheckNames(unittest.TestCase):
	def setUp(self):
		self.repo = Path(tempfile.mkdtemp(prefix="check-names-test."))
		self.addCleanup(shutil.rmtree, self.repo)

		self.git("init", "-q", "-b", "main")
		self.write("app/rule.py", "# Frappe does not run this rule.\nRULE = 1\n")
		self.write("docs/old.md", ROLES)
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

	def check(self, *args, text=None):
		return subprocess.run(
			["python3", str(SCRIPT), "--base", "main", *args],
			cwd=self.repo,
			input=text,
			capture_output=True,
			text=True,
		)

	def assertPasses(self, result):
		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

	def test_old_text_the_branch_does_not_touch_passes(self):
		self.write("app/rule.py", "# Frappe does not run this rule.\nRULE = 2\n")

		self.assertPasses(self.check())

	def test_an_added_comment_with_the_name_fails_and_is_named(self):
		self.write("app/rule.py", "# Frappe does not run this rule.\nRULE = 1\n# ERPNext checks it later.\n")

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("app/rule.py:3: ERPNext", result.stdout)
		self.assertNotIn("app/rule.py:1", result.stdout)

	def test_a_message_in_code_fails_even_in_quotes(self):
		self.write("app/wizard.py", 'frappe.throw(_("Not an ERPNext country."))\n')

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("app/wizard.py:1: ERPNext", result.stdout)

	def test_the_kept_cases_pass(self):
		self.write(
			"app/kept.py",
			"import frappe\n"
			'HEADER = "X-Frappe-CSRF-Token"\n'
			"# Tested on ERPNext v16.50 and Frappe 16.54.\n"
			"# The footer says Sent via ERPNext, and Frappe Helpdesk is its own product.\n"
			'PROVIDER = "Frappe"  # names-ok: the social login provider name\n',
		)
		self.write(
			"docs/kept.md",
			'The screen shows "Built on Frappe". Use `frappe.get_doc` and `ERPNext`.\n'
			"See https://github.com/frappe/erpnext/wiki/Coding-Standards.\n"
			"```\nERPNext in a fenced block\n```\n",
		)

		self.assertPasses(self.check())

	def test_a_new_file_is_read_whole(self):
		self.write("docs/new.md", "The framework is fine.\nERPNext's own list.\n")

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("docs/new.md:2: ERPNext", result.stdout)

	def test_a_moved_file_is_read_only_on_its_changed_lines(self):
		self.git("mv", "docs/old.md", "docs/new.md")
		self.commit("move the roles page")

		self.assertPasses(self.check())

		self.write("docs/new.md", ROLES.replace("A page shows one list.", "Frappe shows one list."))

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("docs/new.md:4: Frappe", result.stdout)
		self.assertNotIn("docs/new.md:1", result.stdout)

	def test_an_edited_line_fails_when_git_diff_uses_other_path_prefixes(self):
		self.git("config", "diff.mnemonicPrefix", "true")
		self.write("app/rule.py", "# Frappe does not run this rule.\nRULE = 1\n# ERPNext checks it later.\n")

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("app/rule.py:3: ERPNext", result.stdout)

	def test_an_edited_line_fails_in_a_file_whose_name_has_a_space(self):
		self.write("docs/my page.md", "A role holds rights.\n")
		self.commit("add a page")
		self.write("docs/my page.md", "A role holds rights.\nERPNext checks them.\n")

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("docs/my page.md:2: ERPNext", result.stdout)

	def test_a_file_name_with_glob_signs_is_read_only_on_its_own_changed_lines(self):
		self.git("checkout", "-q", "main")
		self.write("app/pages/[id].vue", "<!-- ERPNext sends the id. -->\n<p>One</p>\n")
		self.write("app/pages/i.vue", "<p>Two</p>\n")
		self.commit("add pages")
		self.git("checkout", "-q", "-B", "work")
		self.write("app/pages/[id].vue", "<!-- ERPNext sends the id. -->\n<!-- Frappe shows it. -->\n")
		self.write("app/pages/i.vue", "<p>Three</p>\n")

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("app/pages/[id].vue:2: Frappe", result.stdout)
		self.assertNotIn("app/pages/[id].vue:1", result.stdout)

	def test_a_commit_message_with_the_name_fails(self):
		self.write("app/other.py", "OTHER = 1\n")
		self.commit("fix: ERPNext refuses the bill")

		result = self.check()

		self.assertEqual(result.returncode, 1)
		self.assertIn("ERPNext; write", result.stdout)
		self.assertIn("commit ", result.stdout)

	def test_a_name_with_a_hyphen_after_it_fails(self):
		result = self.check("--text", "-", text="# Frappe-style hooks run here.\n")

		self.assertEqual(result.returncode, 1)
		self.assertIn("text:1: Frappe", result.stdout)

	def test_a_number_that_is_not_a_version_fails(self):
		result = self.check("--text", "-", text="We have ERPNext 3 times.\n")

		self.assertEqual(result.returncode, 1)
		self.assertIn("text:1: ERPNext", result.stdout)

	def test_pr_text_is_read_as_markdown(self):
		bad = self.check("--text", "-", text="Free in the framework, ERPNext, CRM and Webshop\n")
		good = self.check("--text", "-", text='Free in the framework, the ERP, CRM and Webshop ("ERPNext")\n')

		self.assertEqual(bad.returncode, 1)
		self.assertIn("text:1: ERPNext", bad.stdout)
		self.assertPasses(good)


if __name__ == "__main__":
	unittest.main()

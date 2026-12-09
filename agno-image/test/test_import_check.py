"""The import check (app/import_check.py): an app's `agents` package imports no ERP code and no package that the Agno
image does not have (agno-image/README.md, "The import check")."""

import textwrap
from pathlib import Path

from app.import_check import refused_imports

TEST_DIR = Path(__file__).resolve().parent


def write_agents(apps: Path, files: dict[str, str]) -> None:
	for name, source in files.items():
		path = apps / "acme_custom" / "agents" / name
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(textwrap.dedent(source))


def test_the_test_apps_agents_import_only_their_own_package_and_the_agno_image() -> None:
	assert refused_imports(TEST_DIR / "apps", {"acme_custom"}) == []


def test_each_import_of_erp_code_or_of_a_package_the_image_has_not_is_named_with_its_file_and_line(
	tmp_path: Path,
) -> None:
	write_agents(
		tmp_path,
		{
			"mail_drafter/__init__.py": "from . import values\nfrom .flow import WORKFLOW\n",
			"mail_drafter/flow.py": "from acme_custom.agents.mail_drafter.values import SENDERS\nfrom ..shared import erp\n",
			"mail_drafter/values.py": """
				import json
				from agno.agent import Agent

				from acme_custom.scheduled_jobs.mail_drafter.values import SENDERS
				import frappe
				from langgraph.graph import StateGraph
				from ... import hooks
				from acme_extra.agents.other import OTHER
				__import__("erpnext")
				importlib.import_module("hub_erp.shared")
			""",
			"shared.py": "erp = None\n",
		},
	)

	assert refused_imports(tmp_path, {"acme_custom", "acme_extra"}) == [
		(
			"acme_custom/agents/mail_drafter/values.py:5 imports acme_custom.scheduled_jobs.mail_drafter.values: ERP code is"
			" not in the Agno image"
		),
		"acme_custom/agents/mail_drafter/values.py:6 imports frappe: ERP code is not in the Agno image",
		"acme_custom/agents/mail_drafter/values.py:7 imports langgraph.graph: not in the Agno image",
		"acme_custom/agents/mail_drafter/values.py:8 imports acme_custom: ERP code is not in the Agno image",
		(
			"acme_custom/agents/mail_drafter/values.py:9 imports acme_extra.agents.other: another app's code: import only"
			" your own agents"
		),
		"acme_custom/agents/mail_drafter/values.py:10 imports erpnext: ERP code is not in the Agno image",
		"acme_custom/agents/mail_drafter/values.py:11 imports hub_erp.shared: ERP code is not in the Agno image",
	]


def test_a_file_that_does_not_parse_is_named(tmp_path: Path) -> None:
	write_agents(tmp_path, {"broken.py": "def broken(:\n"})

	assert refused_imports(tmp_path, {"acme_custom"}) == [
		"acme_custom/agents/broken.py:1 does not parse: invalid syntax"
	]

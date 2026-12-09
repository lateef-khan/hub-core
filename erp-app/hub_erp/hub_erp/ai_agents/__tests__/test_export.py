# License: MIT
"""The export writes what the company's Agno image takes from the ERP image: Agno's own test list and test apps
(agno-image/test/) are what it must write for an app whose hooks.py lists those entries."""

import json
import shutil
import sys
from pathlib import Path

import pytest

from hub_erp.ai_agents import export

AGNO_TEST = Path(__file__).resolve().parents[5] / "agno-image" / "test"
AGENTS_PYPROJECT = '[project]\nname = "{app}"\n\n[project.optional-dependencies]\nagents = {needs}\n'


def files_under(folder: Path) -> dict[str, bytes]:
	return {
		str(path.relative_to(folder)): path.read_bytes()
		for path in sorted(folder.rglob("*"))
		if path.is_file() and "__pycache__" not in path.parts
	}


@pytest.fixture
def source(tmp_path, monkeypatch):
	"""A bench's apps folder. Each app's repo is on the import path, as a bench installs it."""
	apps = tmp_path / "apps"
	apps.mkdir()
	before = set(sys.modules)
	yield apps, monkeypatch.syspath_prepend

	for name in set(sys.modules) - before:
		del sys.modules[name]


def make_app(source, app: str, hooks: str, needs: list[str] | None = None) -> Path:
	apps, on_path = source
	package = apps / app / app
	package.mkdir(parents=True)
	on_path(str(apps / app))
	(package / "__init__.py").write_text("")
	(package / "hooks.py").write_text(hooks)

	if needs is not None:
		(apps / app / "pyproject.toml").write_text(AGENTS_PYPROJECT.format(app=app, needs=json.dumps(needs)))

	return package


def test_an_app_that_lists_the_agno_test_entries_exports_agnos_test_list_and_apps(source, tmp_path):
	rows = json.loads((AGNO_TEST / "agents.json").read_text())
	entries = [{key: row[key] for key in row if key != "app"} for row in rows]
	package = make_app(
		source, "acme_custom", f"hub_erp_agents = {entries!r}\n", ["httpx>=0.28", "rapidfuzz==3.14.3"]
	)
	shutil.copytree(
		AGNO_TEST / "apps" / "acme_custom" / "agents",
		package / "agents",
		ignore=shutil.ignore_patterns("__pycache__"),
	)
	(package / "agents" / "test_agent" / "__tests__").mkdir()
	(package / "agents" / "test_agent" / "__tests__" / "test_agent.py").write_text("import pytest\n")
	(package / "agents" / "__pycache__").mkdir()
	(package / "agents" / "__pycache__" / "x.cpython-314.pyc").write_bytes(b"\0")
	(package / "dealers.py").write_text("import frappe\n")
	make_app(source, "plain_app", "app_name = 'plain_app'\n", ["pandas"])
	out = tmp_path / "out"

	export.export(out, ["plain_app", "acme_custom"])

	assert json.loads((out / "agents.json").read_text()) == rows
	assert files_under(out / "apps") == files_under(AGNO_TEST / "apps")
	assert (out / "requirements.txt").read_text() == "httpx>=0.28\nrapidfuzz==3.14.3\n"


def test_an_app_with_no_pyproject_needs_nothing_more(source, tmp_path):
	package = make_app(
		source,
		"beta_custom",
		"hub_erp_agents = [{'name': 'helper', 'module': 'beta_custom.agents.helper', 'kind': 'agent'}]\n",
	)
	(package / "agents" / "helper").mkdir(parents=True)
	(package / "agents" / "helper" / "__init__.py").write_text("AGENT = None\n")
	out = tmp_path / "out"

	export.export(out, ["beta_custom"])

	assert json.loads((out / "agents.json").read_text()) == [
		{
			"app": "beta_custom",
			"name": "helper",
			"title": "",
			"module": "beta_custom.agents.helper",
			"kind": "agent",
			"schedule": "",
			"items": False,
			"rights": {},
			"chat": False,
		}
	]
	assert (out / "requirements.txt").read_text() == ""


def test_an_entry_whose_package_is_missing_stops_the_export_and_names_it(source, tmp_path, capsys):
	make_app(
		source,
		"gamma_custom",
		"hub_erp_agents = [{'name': 'helper', 'module': 'gamma_custom.agents.helper', 'kind': 'agent'}]\n",
	)
	out = tmp_path / "out"

	assert export.main([str(out), "--apps", "gamma_custom"]) == 1
	assert capsys.readouterr().err == (
		"The module gamma_custom.agents.helper of 'helper' in hub_erp_agents of gamma_custom is not a folder of the app. "
		"Make the package, or fix the module.\n"
	)
	assert not out.exists()


def test_an_app_the_image_does_not_have_stops_the_export_and_names_it(source, tmp_path, capsys):
	assert export.main([str(tmp_path / "out"), "--apps", "missing_custom"]) == 1
	assert capsys.readouterr().err.startswith("The app missing_custom has no hooks.py in this image")

# License: MIT
"""`python -m hub_erp.ai_agents.export <folder> --apps "<app> ..."`: write what the company's Agno image takes from the
ERP image, with no site, no database and no network. The ERP's build runs it in the built ERP image, with the apps the
site installs (`site_apps`), so the build and the site agree (docs/agno/index.md).

It reads `hub_erp_agents` from each app's hooks.py, as the framework does, checks the entries as setup does, and writes
into the folder, which must be empty:

- `agents.json`: each entry with its app, the list Agno serves (agno-image/README.md);
- `apps/<app>/agents/`: the `agents` package of each app that has an entry, and nothing else of the app (no
  `__tests__` and no `__pycache__`);
- `apps/<app>/__init__.py`: an empty file, so `<app>.agents...` imports inside Agno;
- `requirements.txt`: the `agents` optional group of each such app's pyproject.toml.
"""

import argparse
import importlib
import importlib.util
import json
import shutil
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path

from hub_erp.ai_agents.agent_list import KEY, check_agents, entry_of
from hub_erp.ai_agents.types.agent_list_error import AgentListError
from hub_erp.ai_agents.types.listed_agent import ListedAgent

LEFT_OUT = shutil.ignore_patterns("__pycache__", "__tests__")


def export(out: Path, apps: Sequence[str]) -> list[ListedAgent]:
	"""Write the folder for these apps, in this order, and return their entries. AgentListError names a bad entry."""
	if out.exists() and any(out.iterdir()):
		raise AgentListError(f"{out} is not empty. The export writes into an empty folder.")

	agents = [ListedAgent(app, entry_of(app, entry)) for app in apps for entry in hooks_of(app)]
	check_agents(agents)
	listed = list(dict.fromkeys(agent.app for agent in agents))

	for agent in agents:
		folder = package_of(agent.app).joinpath(*agent.entry.module.split(".")[1:])

		if not folder.is_dir():
			raise AgentListError(
				f"The module {agent.entry.module} of '{agent.entry.name}' in {KEY} of {agent.app} is not a folder of "
				f"the app. Make the package, or fix the module."
			)

	(out / "apps").mkdir(parents=True, exist_ok=True)

	for app in listed:
		shutil.copytree(package_of(app) / "agents", out / "apps" / app / "agents", ignore=LEFT_OUT)
		(out / "apps" / app / "__init__.py").touch()

	rows = [{"app": agent.app, **agent.entry.model_dump()} for agent in agents]
	(out / "agents.json").write_text(json.dumps(rows, indent="\t") + "\n")
	needs = dict.fromkeys(need for app in listed for need in agent_needs(app))
	(out / "requirements.txt").write_text("".join(f"{need}\n" for need in needs))

	return agents


def hooks_of(app: str) -> list:
	"""The app's `hub_erp_agents`, from its hooks module, with no site. None or missing: no entry."""
	try:
		hooks = importlib.import_module(f"{app}.hooks")
	except ModuleNotFoundError as error:
		raise AgentListError(f"The app {app} has no hooks.py in this image: {error}.") from error

	return list(getattr(hooks, KEY, None) or [])


def package_of(app: str) -> Path:
	"""The folder of the app's Python package."""
	spec = importlib.util.find_spec(app)

	if spec is None or not spec.submodule_search_locations:
		raise AgentListError(f"The app {app} is not a Python package in this image.")

	return Path(next(iter(spec.submodule_search_locations)))


def agent_needs(app: str) -> list[str]:
	"""The `agents` optional group of the app's pyproject.toml, next to its package. No file or no group: none."""
	pyproject = package_of(app).parent / "pyproject.toml"

	if not pyproject.is_file():
		return []

	groups = tomllib.loads(pyproject.read_text()).get("project", {}).get("optional-dependencies", {})

	return list(groups.get("agents", []))


def main(argv: Sequence[str]) -> int:
	parser = argparse.ArgumentParser(prog="python -m hub_erp.ai_agents.export")
	parser.add_argument("out", type=Path, help="the empty folder to write")
	parser.add_argument("--apps", required=True, help="the apps the site installs, in order, space-separated")
	arguments = parser.parse_args(argv)

	try:
		agents = export(arguments.out, arguments.apps.split())
	except AgentListError as error:
		print(error, file=sys.stderr)
		return 1

	print(f"Exported {len(agents)} entries of {KEY} to {arguments.out}.", file=sys.stderr)

	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))

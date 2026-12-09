"""`python -m app.import_check`: read every import in the `agents` package of each app of agents.json, with no import
run, and refuse ERP code and any package the Agno image does not have. It prints one `<file>:<line> imports <name>:
<why>` line for each, and fails. Read agno-image/README.md, "The import check".

It reads `import`, `from ... import` (a relative one resolved) and `import_module` or `__import__` of a fixed name. An
import it cannot see, a name built at run time, fails at `python -m app.check`, because the image has no ERP code.
"""

import ast
import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path

from app.company_agents import APPS_DIR, MANIFEST, read_manifest

ERP_CODE = ("frappe", "erpnext", "hub_erp")
DYNAMIC_IMPORTS = ("import_module", "__import__")


def refused_imports(apps_dir: Path, apps: set[str]) -> list[str]:
	"""Return one line for each import in `<app>/agents/` of these apps that the Agno image cannot run."""
	problems = []

	for app in sorted(apps):
		for path in sorted((apps_dir / app / "agents").rglob("*.py")):
			where = path.relative_to(apps_dir)

			try:
				found = list(imports_of(path, ".".join(where.with_suffix("").parts[:-1])))
			except SyntaxError as error:
				problems.append(f"{where}:{error.lineno} does not parse: {error.msg}")
				continue

			problems += [
				f"{where}:{line} imports {name}: {why}"
				for line, name in found
				if (why := why_refused(name, app, apps))
			]

	return problems


def imports_of(path: Path, package: str) -> Iterator[tuple[int, str]]:
	"""Yield (line, module) for each import of the file. `package` is the file's own package, for a relative import."""
	for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
		if isinstance(node, ast.Import):
			yield from ((node.lineno, alias.name) for alias in node.names)
		elif isinstance(node, ast.ImportFrom):
			yield from_import(node, package)
		elif isinstance(node, ast.Call) and dynamic_name(node.func) in DYNAMIC_IMPORTS:
			first = node.args[0] if node.args else None

			if (
				isinstance(first, ast.Constant)
				and isinstance(first.value, str)
				and not first.value.startswith(".")
			):
				yield node.lineno, first.value


def from_import(node: ast.ImportFrom, package: str) -> tuple[int, str]:
	"""Return the module of a `from ... import`, a relative one resolved from the file's package."""
	name = "." * node.level + (node.module or "")

	try:
		return node.lineno, importlib.util.resolve_name(name, package)
	except ImportError:
		return node.lineno, name


def dynamic_name(func: ast.expr) -> str:
	if isinstance(func, ast.Name):
		return func.id

	return func.attr if isinstance(func, ast.Attribute) else ""


def why_refused(name: str, app: str, apps: set[str]) -> str:
	"""Why the Agno image cannot import `name` from the agents of `app`, or "" when it can."""
	top = name.split(".")[0]

	if not top:
		return "a relative import above the app"

	if top in apps:
		if top == app and (name == f"{app}.agents" or name.startswith(f"{app}.agents.")):
			return ""

		return (
			"ERP code is not in the Agno image"
			if top == app
			else "another app's code: import only your own agents"
		)

	if top in ERP_CODE:
		return "ERP code is not in the Agno image"

	if importlib.util.find_spec(top) is None:
		return "not in the Agno image"

	return ""


if __name__ == "__main__":
	apps = {entry.app for entry in read_manifest(MANIFEST)}
	problems = refused_imports(APPS_DIR, apps)

	for problem in problems:
		print(problem)

	if problems:
		sys.exit(1)

	print(f"ok: the agents of {', '.join(sorted(apps)) or 'no app'} import no ERP code.")

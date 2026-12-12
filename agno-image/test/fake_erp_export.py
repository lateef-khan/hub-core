"""A fake of the ERP image's `python -m hub_erp.ai_agents.export <folder> --apps "<apps>"`, for test.sh.

It writes what the real export writes (agno-image/README.md, "The company's agents"), from the test agents next to
it in the fake ERP image: `agents.json`, `apps/`, and a `requirements.txt` that names a package the image has. It
takes only the apps `acme_custom`, so a build that does not pass the apps fails.
"""

import argparse
import shutil
from pathlib import Path

FIXTURES = Path("/opt/fake-erp/fixtures")


def main() -> None:
	parser = argparse.ArgumentParser()
	parser.add_argument("out", type=Path)
	parser.add_argument("--apps", required=True)
	arguments = parser.parse_args()

	if arguments.apps != "acme_custom":
		raise SystemExit(f"The fake export takes the apps 'acme_custom', not {arguments.apps!r}.")

	if arguments.out.exists() and any(arguments.out.iterdir()):
		raise SystemExit(f"{arguments.out} is not empty.")

	arguments.out.mkdir(parents=True, exist_ok=True)
	shutil.copytree(FIXTURES / "apps", arguments.out / "apps", ignore=shutil.ignore_patterns("__pycache__"))
	shutil.copy(FIXTURES / "agents.json", arguments.out / "agents.json")
	(arguments.out / "requirements.txt").write_text("pyyaml\n")


if __name__ == "__main__":
	main()

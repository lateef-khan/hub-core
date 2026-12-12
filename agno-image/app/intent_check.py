"""`python -m app.intent_check <folder> [--models <dir>]`: check a company's intent router folder with no ERP, no
database and no network, and print each problem. With `--models` (the folder that holds `intent/` and maybe
`yes_no/`), it also checks the models' labels against intents.yaml.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from hub_agno.intent.check import problems
from hub_agno.intent.types.folder_problems import FolderProblems
from hub_agno.intent.types.router_folder import RouterFolder
from hub_agno.intent.types.router_models import RouterModels


def main(argv: Sequence[str]) -> int:
	parser = argparse.ArgumentParser(prog="python -m app.intent_check")
	parser.add_argument("folder", type=Path, help="the intent router's folder")
	parser.add_argument("--models", type=Path, help="the folder that holds intent/ and maybe yes_no/")
	arguments = parser.parse_args(argv)

	try:
		folder = RouterFolder.read(arguments.folder)
		models = RouterModels.load(arguments.models) if arguments.models else None
		found = problems(folder, models)
	except FolderProblems as error:
		found = error.problems

	for line in found:
		print(f"{arguments.folder}: {line}", file=sys.stderr)

	unchecked = "" if arguments.models else " (models not checked)"
	print(f"{arguments.folder}: {len(found)} problems{unchecked}.")

	return 1 if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))

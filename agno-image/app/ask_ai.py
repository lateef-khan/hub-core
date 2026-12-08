"""`python -m app.ask_ai`: the id of the agent the company names for Ask AI (`ASK_AI` in agno/agents/__init__.py), or
nothing. `just erpnext setup` reads it to connect the ERP's Ask AI chat to that agent.

It only imports the agents: no database, no key and no network.
"""

import os
import sys
from typing import TextIO

from app.company_agents import AGENTS_DIR, load


def main(out: TextIO) -> None:
	ask_ai = load(AGENTS_DIR).ask_ai

	if ask_ai:
		print(ask_ai.id, file=out)


if __name__ == "__main__":
	# Agno logs to standard output in a container, and an agent file may print: only the id goes there.
	line = os.fdopen(os.dup(sys.stdout.fileno()), "w")
	os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
	main(line)
	line.flush()

"""`python -m app.agent_keys [NAME]`: one `<agent> <NAME>_<AGENT>` line for each company agent with a toolkit that
sends its own key of that name, or of any name when there is no NAME. The same lines as `hub-agents agent-keys
[NAME]` prints for Open WebUI's agents.yaml (docs/rust/setup/agent-headers.md).

It only imports the agents: no database, no AgentOS key and no network. `just erpnext setup` reads the lines of
ERPNEXT_AGENT_AUTH to make each agent's ERP user.
"""

import os
import sys
from typing import TextIO

from app.company_agents import AGENTS_DIR, load


def main(names: list[str], out: TextIO) -> None:
	if len(names) > 1:
		raise SystemExit("usage: python -m app.agent_keys [NAME]")

	for agent_id, variable in load(AGENTS_DIR).agent_keys(names[0] if names else None):
		print(agent_id, variable, file=out)


if __name__ == "__main__":
	# Agno logs to standard output in a container, and an agent file may print: only the lines go there.
	lines = os.fdopen(os.dup(sys.stdout.fileno()), "w")
	os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
	main(sys.argv[1:], lines)
	lines.flush()

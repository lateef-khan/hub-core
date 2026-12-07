"""`python -m app.agent_keys [NAME]`: one `<agent> ERPNEXT_AGENT_AUTH_<AGENT>` line for each company agent that uses
erp_tools, as `hub-agents agent-keys` prints for Open WebUI's agents.yaml (docs/rust/setup/agent-headers.md).

It only imports the agents: no database, no AgentOS key and no ERP. `just erpnext setup` reads the lines to make each
agent's ERP user. ERPNEXT_AGENT_AUTH is the only key an agent sends as itself here, so another NAME prints nothing.
"""

import os
import sys
from typing import TextIO

from app.company_agents import AGENTS_DIR, ERP_KEY, load


def main(names: list[str], out: TextIO) -> None:
	if len(names) > 1:
		raise SystemExit("usage: python -m app.agent_keys [NAME]")

	if names and names[0] != ERP_KEY:
		return

	for agent_id, variable in load(AGENTS_DIR).erp_keys.items():
		print(agent_id, variable, file=out)


if __name__ == "__main__":
	# Agno logs to standard output in a container, and an agent file may print: only the lines go there.
	lines = os.fdopen(os.dup(sys.stdout.fileno()), "w")
	os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
	main(sys.argv[1:], lines)
	lines.flush()

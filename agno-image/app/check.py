"""`python -m app.check`: import the company's agents and build the AgentOS app, with no database, no ERP key and
no network. A bad import, a bad argument or a broken Hub Core rule fails it, so `just agno check` finds it before a
deploy, also after an Agno bump. It prints the id of each agent, team and workflow, the id the ERP's code names. Only
its own lines go to stdout: Agno's log goes to stderr.
"""

import os
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.company_agents import AGENTS_DIR, build_agent_os, load

lines = os.fdopen(os.dup(sys.stdout.fileno()), "w")
os.dup2(sys.stderr.fileno(), sys.stdout.fileno())

throwaway_key = (
	Ed25519PrivateKey.generate()
	.public_key()
	.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
	.decode()
)
company = load(AGENTS_DIR)
build_agent_os(company, db=None, verification_keys=[throwaway_key]).get_app()
print(
	f"The AgentOS builds with {len(company.agents)} agents, {len(company.teams)} teams, {len(company.workflows)} workflows.",
	file=lines,
)

for kind, items in (("agent", company.agents), ("team", company.teams), ("workflow", company.workflows)):
	for item in items:
		print(f"{kind} {item.id}", file=lines)

lines.flush()

"""`python -m app.check`: import the entries of agents.json and build the AgentOS app, with an in-memory database, no
ERP key and no network. A bad import, a bad argument or a broken Hub Core rule fails it, so the build finds it
before a deploy, also after an Agno bump. It prints the name of each agent and workflow, the name the ERP calls.
Only its own lines go to stdout: Agno's log goes to stderr.
"""

import os
import sys

from agno.db.in_memory import InMemoryDb
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.company_agents import APPS_DIR, MANIFEST, build_agent_os, load

lines = os.fdopen(os.dup(sys.stdout.fileno()), "w")
os.dup2(sys.stderr.fileno(), sys.stdout.fileno())

throwaway_key = (
	Ed25519PrivateKey.generate()
	.public_key()
	.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
	.decode()
)
company = load(MANIFEST, APPS_DIR)
build_agent_os(company, db=InMemoryDb(), verification_keys=[throwaway_key]).get_app()
print(
	f"The AgentOS builds with {len(company.agents)} agents, {len(company.workflows)} workflows.", file=lines
)

for kind, items in (("agent", company.agents), ("workflow", company.workflows)):
	for item in items:
		print(f"{kind} {item.id}", file=lines)

lines.flush()

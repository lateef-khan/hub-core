"""`python -m app.check`: import the company's agents and build the AgentOS app, with no database, no ERP key and
no network. A bad import, a bad argument or a broken Hub Core rule fails it, so `just agno check` finds it before a
deploy, also after an Agno bump.
"""

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.company_agents import AGENTS_DIR, build_agent_os, load

# The build needs a key to check run notes with. A throwaway one: this command only builds.
throwaway_key = (
	Ed25519PrivateKey.generate()
	.public_key()
	.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
	.decode()
)
company = load(AGENTS_DIR)
build_agent_os(company, db=None, verification_keys=[throwaway_key]).get_app()
print(
	f"The AgentOS builds with {len(company.agents)} agents, {len(company.teams)} teams, {len(company.workflows)} workflows."
)

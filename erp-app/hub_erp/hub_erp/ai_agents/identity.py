# License: MIT
"""The names of an AI agent's own ERP identity (docs/erp-app/ai-agent-users.md).

Each agent of the company apps' `hub_erp_agents`, and each agent of the company's `agents.yaml` that signs in to the
ERP, gets its own user, role and key, named after its name: the agent `mail-drafter` is the user
`hub-ai-mail-drafter@erp.invalid` with the one role `Hub AI mail-drafter`, and its key is
`ERPNEXT_AGENT_AUTH_MAIL_DRAFTER` in secrets/<env>.env. Setup knows an agent user by this name alone. The old shared
users (`shared_users.py`) are not agent users.
"""

USER_PREFIX = "hub-ai-"
USER_DOMAIN = "@erp.invalid"
ROLE_PREFIX = "Hub AI "
KEY_PREFIX = "ERPNEXT_AGENT_AUTH_"


def user_of(agent: str) -> str:
	"""The agent's ERP user."""
	return f"{USER_PREFIX}{agent}{USER_DOMAIN}"


def role_of(agent: str) -> str:
	"""The agent's one role."""
	return f"{ROLE_PREFIX}{agent}"


def key_of(agent: str) -> str:
	"""The agent's key line in secrets/<env>.env: the name in upper case, `-` as `_`."""
	return f"{KEY_PREFIX}{agent.upper().replace('-', '_')}"


def agent_of(user: str | None) -> str | None:
	"""The agent whose user `user` is, or None for any other user."""
	if not user or not user.startswith(USER_PREFIX) or not user.endswith(USER_DOMAIN):
		return None

	return user.removeprefix(USER_PREFIX).removesuffix(USER_DOMAIN) or None

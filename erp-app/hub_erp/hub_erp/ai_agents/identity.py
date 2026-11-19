# License: MIT
"""The names of an AI agent's own ERPNext identity (docs/erp-app/ai-agent-users.md).

Each agent of the company's `agents.yaml` that signs in to ERPNext gets its own user and role, named after its id
there: the agent `mail-drafter` is the user `hub-ai-mail-drafter@erp.invalid` with the one role
`Hub AI mail-drafter`. The guard (`guard.py`) knows an agent user by this name alone. The shared AI reader user,
`hub-ai@erp.invalid`, is not an agent user.
"""

USER_PREFIX = "hub-ai-"
USER_DOMAIN = "@erp.invalid"
ROLE_PREFIX = "Hub AI "


def user_of(agent: str) -> str:
	"""The agent's ERPNext user."""
	return f"{USER_PREFIX}{agent}{USER_DOMAIN}"


def role_of(agent: str) -> str:
	"""The agent's one role."""
	return f"{ROLE_PREFIX}{agent}"


def agent_of(user: str | None) -> str | None:
	"""The agent whose user `user` is, or None for any other user."""
	if not user or not user.startswith(USER_PREFIX) or not user.endswith(USER_DOMAIN):
		return None

	return user.removeprefix(USER_PREFIX).removesuffix(USER_DOMAIN) or None

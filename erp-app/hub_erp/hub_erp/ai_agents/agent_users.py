# License: MIT
"""The "AI agents" step of site setup: each AI agent's own ERP user, role and key (docs/erp-app/ai-agent-users.md).

The agents are the entries of the company apps' `hub_erp_agents` (agent_list.py) and the agents of the company's
`agents.yaml` that sign in to the ERP, which the setup script passes (`AI_AGENTS`, one `<agent> <variable>` line each).
The script also passes every `ERPNEXT_AGENT_AUTH_<AGENT>` line secrets/<env>.env holds, `token <key>:<secret>`. The ERP
owns the rest: what the role may read and whether the user is on are set by an admin, live, and this step never resets
them.
"""

from collections.abc import Iterable, Mapping

import frappe
from frappe.utils.password import get_decrypted_password

from hub_erp.access.roles import make_missing_roles
from hub_erp.ai_agents.identity import USER_DOMAIN, USER_PREFIX, agent_of, key_of, role_of, user_of
from hub_erp.hub_api.types.api_pair import ApiPair
from hub_erp.shared.types.setup_error import SetupError

AGENTS_KEY = "AI_AGENTS"
ROTATE_KEY = "AI_AGENT_ROTATE"


def load_agents(environ: Mapping[str, str], listed: Iterable[str]) -> dict[str, ApiPair | None] | None:
	"""Each agent, those of `hub_erp_agents` (`listed`) first, with the pair secrets/<env>.env holds for it, or None
	when it holds none. None when the setup script passed no agent list at all, so a run by hand leaves every agent
	user as it is. Two agents that give one key stop setup. The agent named for a new key gets None, so the step makes
	it a new pair; one the list lacks stops setup before any change."""
	agents = _read_agents(environ, listed)
	rotate = environ.get(ROTATE_KEY, "").strip()
	if rotate and rotate not in (agents or {}):
		raise SetupError(
			f"{ROTATE_KEY} names {rotate}, which is neither in hub_erp_agents nor an agent in agents.yaml that signs "
			f"in to the ERP."
		)

	if rotate:
		agents[rotate] = None

	return agents


def ensure_agent_users(known: Mapping[str, ApiPair | None]) -> dict[str, ApiPair]:
	"""Makes each agent's role (with desk access, which the ERP's MCP endpoint needs) and user (with that one role,
	on, no welcome mail) when the site lacks them. A role or user that is there is left as it is. Returns a new
	pair for each agent whose known pair is not its user's; any old pair stops working."""
	make_missing_roles(role_of(agent) for agent in known)

	pairs = {}
	for agent, pair in known.items():
		_make_user(agent)
		new_pair = _new_pair_unless_known(user_of(agent), pair)
		if new_pair:
			pairs[agent] = new_pair

	return pairs


def turn_off_dropped_agents(agents: Mapping[str, object]) -> list[str]:
	"""Turns off the user of each agent that is no longer in `agents`, so its key stops at once. Returns those
	users."""
	users = frappe.get_all(
		"User", filters={"name": ["like", f"{USER_PREFIX}%{USER_DOMAIN}"], "enabled": 1}, pluck="name"
	)
	dropped = [user for user in users if agent_of(user) and agent_of(user) not in agents]
	for name in dropped:
		user = frappe.get_doc("User", name)
		user.enabled = 0
		user.save()

	return dropped


def _read_agents(environ: Mapping[str, str], listed: Iterable[str]) -> dict[str, ApiPair | None] | None:
	lines = environ.get(AGENTS_KEY)
	if lines is None:
		return None

	open_webui = [line.split()[0] for line in lines.splitlines() if line.strip()]
	source = dict.fromkeys(open_webui, "agents.yaml") | dict.fromkeys(listed, "hub_erp_agents")
	agents = list(dict.fromkeys([*listed, *open_webui]))
	_stop_on_a_shared_key(agents, source)

	return {agent: ApiPair.from_token_line(environ.get(key_of(agent), "")) for agent in agents}


def _stop_on_a_shared_key(agents: list[str], source: Mapping[str, str]) -> None:
	"""Stop setup when two agents give one key name, and name every agent that gives it, with its list."""
	by_key: dict[str, list[str]] = {}

	for agent in agents:
		by_key.setdefault(key_of(agent), []).append(agent)

	for key, sharing in by_key.items():
		if len(sharing) > 1:
			named = " and ".join(f"the agent {agent} of {source[agent]}" for agent in sharing)
			raise SetupError(
				f"{named[0].upper()}{named[1:]} give the same key name {key}. Give one of them another name."
			)


def _make_user(agent: str) -> None:
	if frappe.db.exists("User", user_of(agent)):
		return

	frappe.get_doc(
		{
			"doctype": "User",
			"email": user_of(agent),
			"first_name": role_of(agent),
			"send_welcome_email": 0,
			"roles": [{"role": role_of(agent)}],
		}
	).insert()


def _new_pair_unless_known(name: str, known: ApiPair | None) -> ApiPair | None:
	user = frappe.get_doc("User", name)
	if (
		known
		and user.api_key == known.key
		and known.secret == get_decrypted_password("User", name, "api_secret", raise_exception=False)
	):
		return None

	pair = ApiPair(frappe.generate_hash(length=32), frappe.generate_hash(length=32))
	user.api_key = pair.key
	user.api_secret = pair.secret
	user.save()
	return pair

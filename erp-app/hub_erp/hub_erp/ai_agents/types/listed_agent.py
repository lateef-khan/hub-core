# License: MIT

from typing import NamedTuple

from hub_erp.ai_agents.types.agent_entry import AgentEntry


class ListedAgent(NamedTuple):
	"""An entry of `hub_erp_agents` and the installed app whose hooks.py lists it."""

	app: str
	entry: AgentEntry

# License: MIT

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# The agent's one name everywhere: its ERP user and role (identity.py), its key, its AI Agent record and its id in Agno.
NAME_PATTERN = r"^[a-z0-9_-]+$"


class AgentEntry(BaseModel):
	"""One entry of a company app's `hub_erp_agents`: an Agno agent or workflow the ERP knows by name
	(docs/erp-app/ai-agents.md is its spec). Hub Core owns this shape, so an unknown field is refused: a typo would
	otherwise drop a field with no word."""

	model_config = ConfigDict(extra="forbid", frozen=True)

	name: str = Field(pattern=NAME_PATTERN)
	# What the AI Agent list shows. Empty: the name.
	title: str = ""
	# The package that defines the agent, inside the app's own `agents` package: `<app>.agents.<package>`.
	module: str
	kind: Literal["agent", "workflow"]
	# A cron line. Empty: the agent runs only when it is called by name or chatted with.
	schedule: str = ""
	# The first rights of the agent's role, given once: `{DocType: [right, ...]}`. A standard right (`read`) or a
	# custom right (a Permission Type of the DocType, such as `tracking_lookup` on Delivery Note).
	rights: dict[str, list[str]] = {}

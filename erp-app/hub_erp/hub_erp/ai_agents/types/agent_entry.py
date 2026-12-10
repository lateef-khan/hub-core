# License: MIT

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

NAME_PATTERN = r"^[a-z0-9_-]+$"


class AgentEntry(BaseModel):
	"""One entry of a company app's `hub_erp_agents`: an Agno agent or workflow the ERP knows by name
	(docs/erp-app/ai-agents.md is its spec). Hub Core owns this shape, so an unknown field is refused: a typo would
	otherwise drop a field with no word."""

	model_config = ConfigDict(extra="forbid", frozen=True)

	name: str = Field(pattern=NAME_PATTERN)
	title: str = ""
	module: str
	kind: Literal["agent", "workflow"]
	schedule: str = ""
	items: StrictBool = False
	rights: dict[str, list[str]] = {}
	chat: StrictBool = False

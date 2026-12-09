from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

NAME_PATTERN = r"^[a-z0-9_-]+$"


class ManifestEntry(BaseModel):
	"""One entry of /srv/agno/agents.json: an entry of a company app's `hub_erp_agents` with its app, as the ERP checked
	it (docs/erp-app/ai-agents.md). Hub Core writes both sides, so an unknown field is refused."""

	model_config = ConfigDict(extra="forbid", frozen=True)

	app: str
	name: str = Field(pattern=NAME_PATTERN)
	title: str = ""
	module: str
	kind: Literal["agent", "workflow"]
	schedule: str = ""
	items: StrictBool = False
	rights: dict[str, list[str]] = {}
	chat: StrictBool = False

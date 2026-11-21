# License: MIT

from pydantic import AliasPath, BaseModel, Field


class AgentModel(BaseModel):
	"""An agent's model record in Open WebUI (`GET /api/v1/models/model`): the ids of the tools Hub Core's setup gave it
	from the company's `open-webui/agents.yaml`. Open WebUI owns the shape, so unknown fields are ignored."""

	tool_ids: list[str] = Field(default_factory=list, validation_alias=AliasPath("meta", "toolIds"))

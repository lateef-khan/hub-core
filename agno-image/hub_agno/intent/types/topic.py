from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AgentTool = Literal["search", "transfer"]


class Topic(BaseModel):
	"""One topic of intents.yaml: the docs, tools and ERP methods the agent gets for a turn about it. The agent sees
	only its turn's topics, so its prompt stays small as the company's docs grow."""

	model_config = ConfigDict(extra="forbid")

	docs: list[str] = Field(description="doc ids; a folder's id brings every doc under it")
	tools: list[AgentTool] = Field(default_factory=list)
	methods: list[str] = Field(
		default_factory=list, description="the ERP methods the agent may call on this topic"
	)
	always: bool = Field(False, description="every agent turn gets it")

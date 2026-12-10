from pydantic import BaseModel, ConfigDict, Field


class ModelServer(BaseModel):
	"""One row of the ERP's AI Settings: an OpenAI-compatible server's base address, its key (empty when it takes
	none) and the model to ask there. Hub Core owns the shape."""

	model_config = ConfigDict(extra="forbid", frozen=True)

	address: str = Field(min_length=1)
	key: str = Field(repr=False)
	model: str = Field(min_length=1)

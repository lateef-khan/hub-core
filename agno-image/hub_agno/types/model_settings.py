from pydantic import BaseModel, ConfigDict

from hub_agno.types.model_server import ModelServer


class ModelSettings(BaseModel):
	"""The ERP's model servers in the order Agno tries them, and the effort of each agent that has one. Hub Core owns
	the shape."""

	model_config = ConfigDict(extra="forbid", frozen=True)

	servers: tuple[ModelServer, ...] = ()
	efforts: dict[str, str] = {}

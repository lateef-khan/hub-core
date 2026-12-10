from pydantic import BaseModel

from hub_agno.types.model_settings import ModelSettings


class ModelSettingsAnswer(BaseModel):
	"""The ERP's answer to Agno's read of the model servers. The framework wraps a method's value in `message` and owns
	the rest of the answer, so other fields are ignored."""

	message: ModelSettings

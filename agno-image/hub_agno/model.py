"""The company's model for its Agno agents, and the settings it reads."""

import os

from agno.models.openai.like import OpenAILike


def required_setting(name: str, what: str) -> str:
	"""Return the environment variable, or stop with a message that names it."""
	value = os.environ.get(name, "").strip()

	if not value:
		raise SystemExit(f"{name} is not set. The Hub's AgentOS needs it: {what}.")

	return value


def company_model() -> OpenAILike:
	"""Return the company's model: any OpenAI-compatible server, from MODEL_BASE_URL, MODEL_API_KEY and MODEL_ID."""
	return OpenAILike(
		base_url=required_setting(
			"MODEL_BASE_URL", "the base URL of the company's OpenAI-compatible model server"
		),
		api_key=required_setting("MODEL_API_KEY", "the key of the company's model server"),
		id=required_setting("MODEL_ID", "the name of the company's model at its server"),
	)

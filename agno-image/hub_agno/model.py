"""The company's model for its Agno agents: the model servers of the ERP's AI Settings, tried in order, and the
settings the AgentOS reads from its environment."""

import os
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from typing import Any

from agno.exceptions import ModelProviderError
from agno.models.fallback import (
	FallbackConfig,
	acall_model_stream_with_fallback,
	acall_model_with_fallback,
	call_model_stream_with_fallback,
	call_model_with_fallback,
)
from agno.models.message import Message
from agno.models.openai.like import OpenAILike
from agno.models.response import ModelResponse

from hub_agno.agent_key_tools import LOADING_ENTRY
from hub_agno.model_servers import current_settings
from hub_agno.types.model_server import ModelServer

NO_SERVER = (
	"No model server: the ERP's AI Settings lists none, or Agno has not read it yet. A System Manager adds one there;"
	" Agno reads it every minute with ERP_SIGNING_KEY."
)


def required_setting(name: str, what: str) -> str:
	"""Return the environment variable, or stop with a message that names it."""
	value = os.environ.get(name, "").strip()

	if not value:
		raise SystemExit(f"{name} is not set. The Hub's AgentOS needs it: {what}.")

	return value


def server_model(server: ModelServer, effort: str | None) -> OpenAILike:
	return OpenAILike(
		id=server.model,
		base_url=server.address,
		api_key=server.key or "not-provided",
		reasoning_effort=effort,
	)


@dataclass
class CompanyModel(OpenAILike):
	"""The ERP's model servers as one Agno model: each call asks the first server, and the next on an error that
	Agno's own fallback takes (a server that is down, a 5xx or a 429). Each call reads the list Agno read last, with
	the effort of `agent`, the entry whose import made the model."""

	id: str = "company-model"
	name: str = "CompanyModel"
	agent: str | None = None

	def servers(self) -> tuple[OpenAILike, FallbackConfig | None]:
		settings = current_settings()

		if not settings.servers:
			raise ModelProviderError(NO_SERVER, model_name=self.name, model_id=self.id)

		effort = settings.efforts.get(self.agent) if self.agent else None
		first, *rest = [server_model(server, effort) for server in settings.servers]

		return first, FallbackConfig(on_error=rest, on_rate_limit=rest) if rest else None

	def response(self, messages: list[Message], **kwargs: Any) -> ModelResponse:
		first, fallback = self.servers()

		return call_model_with_fallback(first, fallback, messages=messages, **kwargs)

	async def aresponse(self, messages: list[Message], **kwargs: Any) -> ModelResponse:
		first, fallback = self.servers()

		return await acall_model_with_fallback(first, fallback, messages=messages, **kwargs)

	def response_stream(self, messages: list[Message], **kwargs: Any) -> Iterator[Any]:
		first, fallback = self.servers()

		yield from call_model_stream_with_fallback(first, fallback, messages=messages, **kwargs)

	async def aresponse_stream(self, messages: list[Message], **kwargs: Any) -> AsyncIterator[Any]:
		first, fallback = self.servers()

		async for event in acall_model_stream_with_fallback(first, fallback, messages=messages, **kwargs):
			yield event


def company_model() -> CompanyModel:
	"""Return the company's model: the ERP's model servers in order, with the effort its AI Agent record sets for the
	entry whose module calls this."""
	loading = LOADING_ENTRY.get()

	return CompanyModel(agent=loading.name if loading else None)

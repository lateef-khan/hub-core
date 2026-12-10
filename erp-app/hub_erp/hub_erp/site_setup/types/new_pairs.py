from typing import NamedTuple

from hub_erp.hub_api.types.api_pair import ApiPair


class NewPairs(NamedTuple):
	"""The API pairs a setup run made new, for the setup script to write into secrets/<env>.env. None, or an
	agent left out: that user kept its pair. `agents` is every AI agent, whose key lines the script keeps."""

	hub_api: ApiPair | None
	ai_agents: dict[str, ApiPair]
	agents: list[str]
	trace_sender: ApiPair | None

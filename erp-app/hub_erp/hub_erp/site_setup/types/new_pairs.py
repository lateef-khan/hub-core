# License: MIT

from typing import NamedTuple

from hub_erp.hub_api.types.api_pair import ApiPair


class NewPairs(NamedTuple):
	"""The API pairs a setup run made new, for the setup script to write into secrets/<env>.env. None: that
	user kept its pair."""

	hub_api: ApiPair | None
	ai_reader: ApiPair | None

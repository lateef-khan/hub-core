# License: MIT

from pydantic import Field

from hub_erp.geolocation.types.here_item import HereItem
from hub_erp.geolocation.types.service_answer import ServiceAnswer


class HereAnswer(ServiceAnswer):
	"""HERE's geocode answer: its items, best first."""

	items: list[HereItem] = Field(default_factory=list)

# License: MIT
"""What an address service is. A service does one or both jobs:

- `suggest(text)`: the places that match what a person is typing, for the list under an address box.
- `geocode(text)`: the best match for the whole text of an Address, for its point on the map.

and `pick(id)` looks one suggested place up again by its id. Each gives `Place`, the one shape every service gives, and
`normalize.py` cleans it. Hub ERP ships Geoapify, LocationIQ, HERE and Nominatim (providers/); another app adds its own by
listing its class under `hub_erp_address_services` in its hooks.py (registry.py), with no change here.

A service that does not answer raises `ServiceError`; `registry.py` then asks the next service in the list.
"""

from abc import ABC
from typing import Any

import requests
from pydantic import TypeAdapter, ValidationError

from hub_erp.geolocation.types.failure_kind import FailureKind
from hub_erp.geolocation.types.place import Place
from hub_erp.geolocation.types.service_error import ServiceError
from hub_erp.geolocation.types.service_settings import ServiceSettings
from hub_erp.shared.http import HttpSession

TIMEOUT_SECONDS = 15
SUGGESTIONS = 5

SUGGEST = "suggest"
GEOCODE = "geocode"


class AddressService(ABC):
	# The credit the service's terms ask for wherever its results show: the suggestion list and the map's credit line.
	attribution = ""
	# Its link, for the suggestion list.
	attribution_url = ""
	# True when its results are OpenStreetMap data, whose licence (ODbL) asks for "© OpenStreetMap contributors" wherever
	# they show, whatever the "Show Service Credit" switch of its row says.
	osm_data = False
	# How long a suggestion call may take. A person is typing, so it is short; a slow service gives way to the next.
	suggest_timeout = 4
	# True when it cannot answer without an API key: Geolocation Settings refuses its row with none (settings_check.py).
	needs_key = False

	def __init__(self, settings: ServiceSettings):
		self.settings = settings

	@classmethod
	def does(cls, job: str) -> bool:
		"""True when the service does `job` (SUGGEST or GEOCODE): it has its own `suggest` or `geocode`."""
		return getattr(cls, job) is not getattr(AddressService, job)

	def suggest(self, text: str) -> list[Place]:
		"""Up to SUGGESTIONS places that match `text`, best first."""
		raise NotImplementedError

	def pick(self, id: str) -> Place | None:
		"""The place a suggestion named, looked up again by its id. A service with no lookup gives None, and the place
		kept from the suggestion is used (autocomplete/suggestions.py)."""
		return None

	def geocode(self, text: str) -> Place | None:
		"""The best match for `text`, or None when the service finds none."""
		raise NotImplementedError

	def get_json(
		self,
		url: str,
		params: dict,
		headers: dict | None = None,
		timeout: float = TIMEOUT_SECONDS,
		shape: Any = None,
	):
		"""The JSON answer of a GET, read as `shape` (a pydantic model or type) when one is given; None when the service
		found no match. A failed call, and an answer that is not JSON or not in `shape`, is a `ServiceError`, so the
		caller asks the next service. The session does not retry: a 429 is a RATE_LIMIT at once, so the registry asks the
		next service with no wait."""
		name = type(self).__name__

		def unanswered(error: requests.RequestException) -> ServiceError:
			kind = FailureKind.TIMEOUT if isinstance(error, requests.Timeout) else FailureKind.NO_NETWORK
			return ServiceError(f"{name} did not answer: {type(error).__name__}", kind)

		with HttpSession(unanswered, retries=0) as http:
			response = http.get(url, params=params, headers=headers or {}, timeout=timeout)

		if self.no_match(response):
			return None

		if response.status_code >= 400:
			# The status, never the URL: the URL holds the key.
			raise ServiceError(
				f"{name} answered HTTP {response.status_code}", failure_kind(response.status_code)
			)

		try:
			answer = response.json()
		except ValueError:
			raise ServiceError(f"{name} answered with no JSON", FailureKind.BAD_ANSWER) from None

		if shape is None:
			return answer

		try:
			return TypeAdapter(shape).validate_python(answer)
		except ValidationError:
			# Not the error's text: it quotes the answer, which can hold a person's address.
			raise ServiceError(
				f"{name} answered in a shape its docs do not give", FailureKind.BAD_ANSWER
			) from None

	def no_match(self, response) -> bool:
		"""True when the service answers "nothing found" with an error status, as LocationIQ does with 404."""
		return False


def failure_kind(status: int) -> FailureKind:
	"""What an error status means. 402 is no credit left, 429 too many calls, 401 and 403 a refused key."""
	if status == 402:
		return FailureKind.OUT_OF_CREDIT

	if status == 429:
		return FailureKind.RATE_LIMIT

	if status in (401, 403):
		return FailureKind.REFUSED_KEY

	if status >= 500:
		return FailureKind.SERVER_ERROR

	return FailureKind.BAD_ANSWER

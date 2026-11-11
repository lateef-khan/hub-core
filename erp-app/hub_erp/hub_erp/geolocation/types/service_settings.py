# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class ServiceSettings:
	"""What an address service is built with, from its row in Geolocation Settings: its API key (Geoapify, LocationIQ,
	HERE), the server of a self-hosted Nominatim, the language of the answers, and the User-Agent that names this site."""

	api_key: str
	base_url: str
	lang: str
	user_agent: str

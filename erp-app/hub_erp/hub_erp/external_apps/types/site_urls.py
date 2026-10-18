# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class SiteUrls:
	"""The addresses of the apps ERPNext frames, from the site config (front_door/setup.py writes them). An
	empty one is not set."""

	# The Hub, such as https://hub.example.com.
	hub_url: str
	# Desk (Chatwoot), such as https://desk.example.com.
	desk_url: str

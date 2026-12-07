# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class ServiceRow:
	"""A row of the Tracking Services table of Tracking Settings, as the settings check reads it."""

	# The row's number in the table, as the person counts it.
	index: int
	service: str
	has_key: bool
	has_secret: bool = False

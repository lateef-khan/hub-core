# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class ServerRow:
	"""A row of the Model Servers table of AI Settings, as the settings check reads it. `index` is the row's number
	as the person counts it."""

	index: int
	address: str
	model: str

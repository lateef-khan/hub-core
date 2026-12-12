import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Slot(BaseModel):
	"""A value the caller says, found by a regex with one group, matched without case.

	`check` is an ERP method that answers `{"found": true | false}` for `{"value": ...}`. With one, the slot's value
	points to its intent only when the method finds it.
	"""

	model_config = ConfigDict(extra="forbid")

	pattern: str
	check: str | None = Field(None, description="the ERP method that says whether the value is real")

	@field_validator("pattern")
	@classmethod
	def one_group(cls, pattern: str) -> str:
		"""Refuse a regex that does not compile or does not have exactly one group."""
		try:
			groups = re.compile(pattern).groups
		except re.error as error:
			raise ValueError(f"{pattern!r} is not a regex: {error}") from error

		if groups != 1:
			raise ValueError(f"{pattern!r} has {groups} groups; a slot's regex has exactly one")

		return pattern

	def find(self, text: str) -> str | None:
		"""Return the value in text, or None."""
		match = re.search(self.pattern, text, re.IGNORECASE)

		return match.group(1) if match else None

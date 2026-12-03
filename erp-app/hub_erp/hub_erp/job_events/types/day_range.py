# License: MIT

import re
from datetime import date

from pydantic import BaseModel, ConfigDict, field_validator

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)


class DayRange(BaseModel):
	"""The dates the Job Events page sends to `get_day_links`. Hub Core owns the shape, so extra fields are refused."""

	model_config = ConfigDict(extra="forbid")

	from_date: date
	to_date: date

	@field_validator("from_date", "to_date", mode="before")
	@classmethod
	def _iso_text(cls, value: object) -> object:
		"""Only a `YYYY-MM-DD` text: not a number, which pydantic would read as a Unix time, nor another ISO form."""
		if isinstance(value, str) and ISO_DATE.fullmatch(value):
			return date.fromisoformat(value)
		raise ValueError("a date is a YYYY-MM-DD text")

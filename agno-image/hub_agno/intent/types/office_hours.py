from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OfficeHours(BaseModel):
	"""When a department takes a transfer, in the shape of the hub program's clock (`POST /clock/open_now`)."""

	model_config = ConfigDict(extra="forbid")

	time_zone: str
	week: dict[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"], str]
	closed: list[str | dict[str, str]]
	special: list[dict[str, str]] = Field(default_factory=list)

	@field_validator("time_zone")
	@classmethod
	def known_zone(cls, time_zone: str) -> str:
		try:
			ZoneInfo(time_zone)
		except (ZoneInfoNotFoundError, ValueError) as error:
			raise ValueError(f"{time_zone!r} is not a time zone") from error

		return time_zone

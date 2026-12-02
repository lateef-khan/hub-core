# License: MIT

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from hub_erp.shipping.types.shipment import TRACKING_LENGTH


class TrackRequest(BaseModel):
	"""The arguments of `hub_erp.shipping.tracking.api.track`, from a person's card or an AI agent. Hub Core owns them,
	so an unknown one is refused."""

	model_config = ConfigDict(extra="forbid", frozen=True)

	# Spaces are taken out and letters made capital, as a label prints and a person reads it: "1z 999" is 1Z999.
	tracking_number: str = Field(min_length=1, max_length=TRACKING_LENGTH, pattern=r"^[A-Z0-9-]+$")
	# A carrier ("FedEx") or a Transporter (a Supplier's name); blank when the caller does not know it.
	carrier: str | None = Field(default=None, max_length=140)
	# True asks the provider again, unless the kept answer is very new (lookup.py).
	fresh: bool = False

	@field_validator("tracking_number", mode="before")
	@classmethod
	def as_printed(cls, value):
		return re.sub(r"\s+", "", value).upper() if isinstance(value, str) else value

	@field_validator("carrier", mode="before")
	@classmethod
	def blank_is_none(cls, value):
		return (value.strip() or None) if isinstance(value, str) else value

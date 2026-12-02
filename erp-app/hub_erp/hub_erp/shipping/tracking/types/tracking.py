# License: MIT

from pydantic import BaseModel, ConfigDict

from hub_erp.shipping.tracking.types.failure_code import FailureCode
from hub_erp.shipping.tracking.types.tracking_status import TrackingStatus


class TrackingEvent(BaseModel):
	"""One scan of the parcel. `time` is in the site's time zone (`YYYY-MM-DD HH:MM:SS`); `place` is the city, state
	and country the carrier gave, joined."""

	model_config = ConfigDict(extra="forbid")

	time: str | None = None
	place: str | None = None
	description: str
	status: TrackingStatus = TrackingStatus.UNKNOWN


class Failure(BaseModel):
	model_config = ConfigDict(extra="forbid")

	code: FailureCode
	message: str


class Tracking(BaseModel):
	"""The answer of `hub_erp.shipping.tracking.api.track`, the same for every carrier and provider. Hub Core owns it,
	so an unknown field is refused. docs/erp-app/tracking/answer.md is its spec."""

	model_config = ConfigDict(extra="forbid")

	tracking_number: str
	# The carrier's key (`fedex`) and name (`FedEx`); None when no carrier was found.
	carrier: str | None = None
	carrier_name: str | None = None
	status: TrackingStatus = TrackingStatus.UNKNOWN
	# The carrier's own words for the status, as it gave them.
	status_text: str | None = None
	# A day (`YYYY-MM-DD`) or a time in the site's time zone (`YYYY-MM-DD HH:MM:SS`).
	estimated_delivery: str | None = None
	last_update: TrackingEvent | None = None
	# Newest first.
	events: list[TrackingEvent] = []
	# The carrier's public tracking page; None when the carrier is unknown.
	link: str | None = None
	# The provider that was asked; None when none is set up for the carrier (the answer is the link only).
	provider: str | None = None
	failure: Failure | None = None
	# When the provider was asked, in the site's time zone: a kept answer keeps its first time.
	checked_at: str | None = None

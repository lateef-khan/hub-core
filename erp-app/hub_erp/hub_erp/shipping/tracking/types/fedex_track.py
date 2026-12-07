# License: MIT
"""FedEx's OAuth token, its Track by Tracking Number answer and its error answer, as far as Hub Core reads them
(https://developer.fedex.com/api/en-us/catalog/authorization/v1/docs.html,
https://developer.fedex.com/api/en-us/catalog/track/v1/docs.html). FedEx owns the shapes, so an unknown field is ignored.
FedEx names its fields in camelCase; here they are snake_case, read through their camelCase alias."""

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class FedExModel(BaseModel):
	model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class FedExToken(BaseModel):
	"""The answer of `POST /oauth/token`. Its fields are snake_case at FedEx too."""

	access_token: str = Field(min_length=1)
	# Seconds; FedEx's standard is one hour.
	expires_in: int = 0


class FedExErrorDetail(FedExModel):
	code: str = ""
	message: str = ""


class FedExError(FedExModel):
	"""An error answer: `{"transactionId", "errors": [{"code", "message"}]}`."""

	errors: list[FedExErrorDetail] = []


class FedExAddress(FedExModel):
	city: str | None = None
	state_or_province_code: str | None = None
	country_code: str | None = None


class FedExReason(FedExModel):
	reason_description: str | None = None


class FedExStatus(FedExModel):
	"""`latestStatusDetail`: the status now, as a code (`DL`) and in words."""

	code: str | None = None
	derived_code: str | None = None
	description: str | None = None
	status_by_locale: str | None = None
	# The cause of an exception or a delay.
	ancillary_details: list[FedExReason] = []


class FedExScanEvent(FedExModel):
	# ISO 8601, the scan's local time with its offset.
	date: str | None = None
	event_type: str | None = None
	derived_status_code: str | None = None
	event_description: str | None = None
	exception_description: str | None = None
	scan_location: FedExAddress | None = None


class FedExDateAndTime(FedExModel):
	"""One of the shipment's days: `type` is ESTIMATED_DELIVERY, ACTUAL_DELIVERY, SHIP and the like."""

	type: str | None = None
	date_time: str | None = None


class FedExTimeRange(FedExModel):
	begins: str | None = None
	ends: str | None = None


class FedExTimeWindow(FedExModel):
	window: FedExTimeRange | None = None


class FedExTrackResult(FedExModel):
	latest_status_detail: FedExStatus | None = None
	scan_events: list[FedExScanEvent] = []
	date_and_times: list[FedExDateAndTime] = []
	estimated_delivery_time_window: FedExTimeWindow | None = None
	# Set, in an answer of HTTP 200, when FedEx has no status for this number (TRACKING.TRACKINGNUMBER.NOTFOUND).
	error: FedExErrorDetail | None = None


class FedExCompleteResult(FedExModel):
	tracking_number: str | None = None
	# More than one when FedEx has two shipments under the number.
	track_results: list[FedExTrackResult] = Field(min_length=1)


class FedExOutput(FedExModel):
	complete_track_results: list[FedExCompleteResult] = Field(min_length=1)


class FedExTrackAnswer(FedExModel):
	output: FedExOutput

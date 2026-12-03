# License: MIT
"""EasyPost's Tracker, as far as Hub Core reads it (https://docs.easypost.com/docs/trackers). EasyPost owns the shape,
so an unknown field is ignored. Its own examples give a blank text as `null` or `""`, so both are read as none."""

from pydantic import BaseModel


class EasyPostLocation(BaseModel):
	city: str | None = None
	state: str | None = None
	country: str | None = None


class EasyPostDetail(BaseModel):
	"""One event (`TrackingDetail`)."""

	message: str | None = None
	description: str | None = None
	status: str | None = None
	status_detail: str | None = None
	# ISO 8601: the event's local time with its offset, or UTC (`Z`) when EasyPost could not place it.
	datetime: str | None = None
	tracking_location: EasyPostLocation | None = None


class EasyPostCarrierDetail(BaseModel):
	est_delivery_date_local: str | None = None
	est_delivery_time_local: str | None = None


class EasyPostTracker(BaseModel):
	id: str
	tracking_code: str
	status: str | None = None
	status_detail: str | None = None
	est_delivery_date: str | None = None
	carrier: str | None = None
	# Oldest first.
	tracking_details: list[EasyPostDetail] = []
	carrier_detail: EasyPostCarrierDetail | None = None
	public_url: str | None = None


class EasyPostErrorBody(BaseModel):
	code: str = ""


class EasyPostError(BaseModel):
	"""An error answer: `{"error": {"code", "message", "errors"}}` (https://docs.easypost.com/docs/errors)."""

	error: EasyPostErrorBody

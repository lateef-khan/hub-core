# License: MIT
"""EasyPost's Trackers API as a tracking provider (docs/erp-app/tracking/easypost.md).

EasyPost bills a tracker when it is made. A second `POST /v2/trackers` with the same tracking code and carrier, within
three months, gives the first tracker back and bills nothing; `GET /v2/trackers/{id}` bills nothing. So the tracker's id
is kept in the framework's cache for a year: a number seen before is read by its id, and a number never seen (or whose
id is gone from the cache, or from EasyPost) is made, which costs at most once. The carrier is always sent, the same
text each time, because EasyPost's match of a second create counts the carrier.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import frappe
import requests
from frappe import _
from frappe.utils import get_system_timezone
from pydantic import ValidationError

from hub_erp.shared.http import HttpSession
from hub_erp.shipping.tracking.provider import TrackingProvider
from hub_erp.shipping.tracking.types.carrier import Carrier
from hub_erp.shipping.tracking.types.easypost_tracker import EasyPostDetail, EasyPostError, EasyPostTracker
from hub_erp.shipping.tracking.types.failure_code import FailureCode
from hub_erp.shipping.tracking.types.tracking import Tracking, TrackingEvent
from hub_erp.shipping.tracking.types.tracking_error import TrackingError
from hub_erp.shipping.tracking.types.tracking_status import TrackingStatus

API = "https://api.easypost.com/v2"
TIMEOUT_SECONDS = 10
TRACKER_ID_PREFIX = "hub_erp_tracking_easypost_tracker"
TRACKER_ID_KEEP_SECONDS = 365 * 24 * 3600

# EasyPost's carrier text of each carrier Hub Core knows (https://docs.easypost.com/docs/trackers, "Carrier Tracking
# Strings"). A carrier not here is not asked: its answer is the link only.
CARRIER_CODES = {"usps": "USPS", "ups": "UPS", "fedex": "FedEx", "dhl": "DHLExpress"}
_CARRIER_KEYS = {code.casefold(): key for key, code in CARRIER_CODES.items()}

# EasyPost's tracker statuses on Hub Core's list. Waiting at a pickup point is still on its way to the buyer; a failure
# and a cancelled tracker need a person; EasyPost's `error` is a status it could not read.
STATUSES = {
	"pre_transit": TrackingStatus.PRE_TRANSIT,
	"in_transit": TrackingStatus.IN_TRANSIT,
	"out_for_delivery": TrackingStatus.OUT_FOR_DELIVERY,
	"available_for_pickup": TrackingStatus.IN_TRANSIT,
	"delivered": TrackingStatus.DELIVERED,
	"return_to_sender": TrackingStatus.RETURNED,
	"failure": TrackingStatus.EXCEPTION,
	"cancelled": TrackingStatus.EXCEPTION,
	"error": TrackingStatus.UNKNOWN,
	"unknown": TrackingStatus.UNKNOWN,
}


class EasyPost(TrackingProvider):
	name = "EasyPost"

	def tracks(self, carrier: Carrier | None) -> bool:
		return carrier is not None and carrier.key in CARRIER_CODES

	def track(self, number: str, carrier: Carrier | None) -> Tracking:
		code = CARRIER_CODES[carrier.key]
		id_key = f"{TRACKER_ID_PREFIX}:{code}:{number}"
		tracker_id = frappe.cache.get_value(id_key)
		tracker = self._call("GET", f"/trackers/{tracker_id}", number, carrier) if tracker_id else None
		if tracker is None:
			body = {"tracker": {"tracking_code": number, "carrier": code}}
			tracker = self._call("POST", "/trackers", number, carrier, body)
			frappe.cache.set_value(id_key, tracker.id, expires_in_sec=TRACKER_ID_KEEP_SECONDS)

		return tracking_of(tracker, number)

	def _call(self, method: str, path: str, number: str, carrier: Carrier, body: dict | None = None):
		"""The tracker EasyPost answers with; None for a tracker id it no longer has."""
		# A second create of the same tracker gives the first back and bills nothing, so a POST is safe to repeat.
		with HttpSession(unanswered, timeout=TIMEOUT_SECONDS, retry_post=True) as http:
			response = http.request(method, f"{API}{path}", json=body, auth=(self.key, ""))

		if method == "GET" and response.status_code == 404:
			return None

		if response.status_code >= 400:
			raise refusal(response, number, carrier)

		try:
			return EasyPostTracker.model_validate(response.json())
		except ValueError:
			# A pydantic ValidationError is a ValueError, and so is a body that is not JSON.
			raise TrackingError(
				FailureCode.BAD_ANSWER, _("EasyPost gave an answer Hub Core could not read.")
			) from None


def unanswered(_error: requests.RequestException) -> TrackingError:
	return TrackingError(FailureCode.UNAVAILABLE, _("EasyPost did not answer. Try again later."))


def refusal(response, number: str, carrier: Carrier) -> TrackingError:
	"""EasyPost's error answer as Hub Core's failure. The message names EasyPost's code, never its key or the body."""
	status = response.status_code
	try:
		code = EasyPostError.model_validate(response.json()).error.code
	except ValueError, ValidationError:
		code = ""

	if status in (401, 403):
		return TrackingError(
			FailureCode.REFUSED_KEY,
			_("EasyPost refused the key ({0}). An admin checks the key in Tracking Settings.").format(
				code or status
			),
		)

	if status == 402 or code == "TRACKER.NO_CARRIER_ACCOUNT":
		return TrackingError(
			FailureCode.NOT_SET_UP,
			_(
				"The EasyPost account cannot track {0} parcels ({1}). An admin adds the carrier, or payment, in EasyPost."
			).format(carrier.name, code or status),
		)

	if status == 429:
		return TrackingError(
			FailureCode.RATE_LIMITED, _("EasyPost had too many calls. Try again in a minute.")
		)

	if status >= 500:
		return TrackingError(FailureCode.UNAVAILABLE, _("EasyPost is not answering. Try again later."))

	return TrackingError(
		FailureCode.NOT_FOUND,
		_("EasyPost does not know {0} as a {1} tracking number ({2}).").format(
			number, carrier.name, code or status
		),
	)


def tracking_of(tracker: EasyPostTracker, number: str) -> Tracking:
	"""Hub Core's answer of an EasyPost tracker: its events newest first, its times in the site's time zone."""
	events = [event_of(detail) for detail in reversed(tracker.tracking_details)]
	newest = next((event.description for event in events if event.description), None)

	return Tracking(
		tracking_number=number,
		carrier=_CARRIER_KEYS.get((tracker.carrier or "").casefold()),
		status=STATUSES.get(tracker.status or "", TrackingStatus.UNKNOWN),
		status_text=newest or words(tracker.status_detail),
		estimated_delivery=estimated(tracker),
		events=events,
		link=tracker.public_url or None,
	)


def event_of(detail: EasyPostDetail) -> TrackingEvent:
	where = detail.tracking_location
	place = ", ".join(filter(None, (where.city, where.state, where.country))) if where else ""

	return TrackingEvent(
		time=site_time(detail.datetime),
		place=place or None,
		description=detail.message or detail.description or words(detail.status_detail) or "",
		status=STATUSES.get(detail.status or "", TrackingStatus.UNKNOWN),
	)


def estimated(tracker: EasyPostTracker) -> str | None:
	"""The carrier's own day (and time) of delivery, at the destination, else EasyPost's estimate in the site's time."""
	local = tracker.carrier_detail
	if local and local.est_delivery_date_local:
		return " ".join(filter(None, (local.est_delivery_date_local, local.est_delivery_time_local)))

	return site_time(tracker.est_delivery_date)


def site_time(text: str | None) -> str | None:
	"""An ISO 8601 time as `YYYY-MM-DD HH:MM:SS` in the site's time zone; one with no offset is kept as it reads."""
	if not text:
		return None

	try:
		found = datetime.fromisoformat(text)
	except ValueError:
		return None

	if found.tzinfo:
		found = found.astimezone(ZoneInfo(get_system_timezone()))

	return found.strftime("%Y-%m-%d %H:%M:%S")


def words(code: str | None) -> str | None:
	"""EasyPost's `status_detail` as words: `arrived_at_facility` is "Arrived at facility"."""
	return code.replace("_", " ").capitalize() if code else None

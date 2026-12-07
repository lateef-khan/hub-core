# License: MIT
"""FedEx's Track API (Basic Integrated Visibility) as a tracking provider, for FedEx numbers only
(docs/erp-app/tracking/fedex.md).

A call needs a bearer token, bought with the project's API Key and Secret Key and good for an hour. FedEx answers too
many logins from one address with 403 for ten minutes, so the token is kept in the framework's cache for its life,
under a hash of the server and the keys. A track call that FedEx refuses with 401 buys one new token and asks again.
"""

import hashlib
from datetime import datetime

import frappe
import requests
from frappe import _
from pydantic import ValidationError

from hub_erp.shared.http import HttpSession
from hub_erp.shipping.tracking.provider import TrackingProvider
from hub_erp.shipping.tracking.providers.easypost import site_time
from hub_erp.shipping.tracking.types.carrier import Carrier
from hub_erp.shipping.tracking.types.failure_code import FailureCode
from hub_erp.shipping.tracking.types.fedex_track import (
	FedExError,
	FedExScanEvent,
	FedExStatus,
	FedExToken,
	FedExTrackAnswer,
	FedExTrackResult,
)
from hub_erp.shipping.tracking.types.tracking import Tracking, TrackingEvent
from hub_erp.shipping.tracking.types.tracking_error import TrackingError
from hub_erp.shipping.tracking.types.tracking_status import TrackingStatus

API = "https://apis.fedex.com"
SANDBOX_API = "https://apis-sandbox.fedex.com"
TIMEOUT_SECONDS = 10
TOKEN_PREFIX = "hub_erp_tracking_fedex_token"
# A token is dropped this long before FedEx ends it, so no call leaves with a token that ends on the way.
TOKEN_MARGIN_SECONDS = 60
FEDEX = "fedex"

# FedEx's status and scan codes on Hub Core's list ("Tracking Event Codes for Basic Integrated Visibility API" and
# "Status Code and Statuses for Webhook Tracking Events", https://developer.fedex.com/api/en-us/guides/api-reference.html).
# A code not here is `unknown`.
STATUSES = {
	# Label made, data sent, pickup on its way or late: FedEx does not hold the parcel yet.
	**dict.fromkeys(("OC", "MD", "DS", "PD"), TrackingStatus.PRE_TRANSIT),
	# In FedEx's hands, held at a FedEx location for pickup, at customs, or with a new delivery day.
	**dict.fromkeys(
		(
			"DO", "PU", "IP", "IT", "AF", "AR", "DP", "TR", "DR", "PM", "CH", "AC", "OX", "IN",
			"CC", "CP", "EA", "HP", "US", "AE", "AO", "DY",
		),
		TrackingStatus.IN_TRANSIT,
	),
	"OD": TrackingStatus.OUT_FOR_DELIVERY,
	"DL": TrackingStatus.DELIVERED,
	"RS": TrackingStatus.RETURNED,
	# A delivery or shipment exception, a delay, a customs delay, or a shipment the sender cancelled: a person looks.
	**dict.fromkeys(("DE", "DD", "SE", "CD", "CA"), TrackingStatus.EXCEPTION),
}  # fmt: skip


class FedEx(TrackingProvider):
	name = "FedEx"
	needs_secret = True

	def tracks(self, carrier: Carrier | None) -> bool:
		return carrier is not None and carrier.key == FEDEX

	def track(self, number: str, carrier: Carrier | None) -> Tracking:
		host = SANDBOX_API if self.sandbox else API
		# New keys, or the other server, get their own token; the cache key holds no key itself.
		login = "\n".join((host, self.key, self.secret))
		token_key = f"{TOKEN_PREFIX}:{hashlib.sha256(login.encode()).hexdigest()}"
		body = {
			"includeDetailedScans": True,
			"trackingInfo": [{"trackingNumberInfo": {"trackingNumber": number}}],
		}

		token = frappe.cache.get_value(token_key)
		response = self._post(f"{host}/track/v1/trackingnumbers", json=body, token=token) if token else None
		if response is None or response.status_code == 401:
			token = self._log_in(host, token_key)
			response = self._post(f"{host}/track/v1/trackingnumbers", json=body, token=token)

		if response.status_code >= 400:
			raise refusal(response, number)

		try:
			answer = FedExTrackAnswer.model_validate(response.json())
		except ValueError:
			# A pydantic ValidationError is a ValueError, and so is a body that is not JSON.
			raise TrackingError(
				FailureCode.BAD_ANSWER, _("FedEx gave an answer Hub Core could not read.")
			) from None

		# The first of FedEx's shipments under the number, when it has two.
		result = answer.output.complete_track_results[0].track_results[0]
		if result.error and result.error.code:
			raise TrackingError(
				FailureCode.NOT_FOUND,
				_("FedEx has no status for {0} ({1}).").format(number, result.error.code),
			)

		return tracking_of(result, number)

	def _log_in(self, host: str, token_key: str) -> str:
		"""A new token, kept for its life (https://developer.fedex.com/api/en-us/catalog/authorization/v1/docs.html)."""
		form = {"grant_type": "client_credentials", "client_id": self.key, "client_secret": self.secret}
		response = self._post(f"{host}/oauth/token", data=form)
		if response.status_code >= 400:
			raise login_refusal(response)

		try:
			token = FedExToken.model_validate(response.json())
		except ValueError:
			raise TrackingError(
				FailureCode.BAD_ANSWER, _("FedEx gave an answer Hub Core could not read.")
			) from None

		if token.expires_in > TOKEN_MARGIN_SECONDS:
			frappe.cache.set_value(
				token_key, token.access_token, expires_in_sec=token.expires_in - TOKEN_MARGIN_SECONDS
			)

		return token.access_token

	def _post(
		self, url: str, *, json: dict | None = None, data: dict | None = None, token: str | None = None
	):
		# A login and a track call change nothing at FedEx, so a POST is safe to repeat.
		headers = {"Authorization": f"Bearer {token}"} if token else None
		with HttpSession(unanswered, timeout=TIMEOUT_SECONDS, retry_post=True) as http:
			return http.post(url, json=json, data=data, headers=headers)


def unanswered(_error: requests.RequestException) -> TrackingError:
	return TrackingError(FailureCode.UNAVAILABLE, _("FedEx did not answer. Try again later."))


def error_code(response) -> str:
	"""FedEx's first error code (`NOT.AUTHORIZED.ERROR`), or the HTTP status when the body has none."""
	try:
		errors = FedExError.model_validate(response.json()).errors
	except ValueError, ValidationError:
		errors = []

	return next((error.code for error in errors if error.code), str(response.status_code))


def login_refusal(response) -> TrackingError:
	"""FedEx's refusal of a login. The message names FedEx's code, never a key or the body."""
	status = response.status_code
	code = error_code(response)

	# FedEx refuses every login from an address that asked too often, for ten minutes
	# (https://developer.fedex.com/api/en-us/guides/ratelimits.html, "Thresholds").
	if status in (403, 429):
		return TrackingError(
			FailureCode.RATE_LIMITED,
			_("FedEx had too many logins from this server ({0}). Try again later.").format(code),
		)

	if status >= 500:
		return TrackingError(FailureCode.UNAVAILABLE, _("FedEx is not answering. Try again later."))

	return TrackingError(
		FailureCode.REFUSED_KEY,
		_(
			"FedEx refused the API Key and Secret Key ({0}). An admin checks them, and the Environment, in Tracking Settings."
		).format(code),
	)


def refusal(response, number: str) -> TrackingError:
	"""FedEx's refusal of a track call as Hub Core's failure. The message names FedEx's code, never a key or the body."""
	status = response.status_code
	code = error_code(response)

	if status in (401, 403):
		return TrackingError(
			FailureCode.REFUSED_KEY,
			_(
				"FedEx refused the keys ({0}). An admin checks that the FedEx project has the Track API, and its keys in Tracking Settings."
			).format(code),
		)

	if status == 429:
		return TrackingError(
			FailureCode.RATE_LIMITED, _("FedEx had too many calls ({0}). Try again later.").format(code)
		)

	if status >= 500:
		return TrackingError(FailureCode.UNAVAILABLE, _("FedEx is not answering. Try again later."))

	return TrackingError(FailureCode.NOT_FOUND, _("FedEx has no status for {0} ({1}).").format(number, code))


def tracking_of(result: FedExTrackResult, number: str) -> Tracking:
	"""Hub Core's answer of a FedEx track result: its scans newest first, their times in the site's time zone."""
	events = sorted(
		(event_of(scan) for scan in result.scan_events), key=lambda event: event.time or "", reverse=True
	)
	latest = result.latest_status_detail or FedExStatus()

	return Tracking(
		tracking_number=number,
		carrier=FEDEX,
		status=STATUSES.get(latest.derived_code or latest.code or "", TrackingStatus.UNKNOWN),
		status_text=status_text(latest)
		or next((event.description for event in events if event.description), None),
		estimated_delivery=estimated(result),
		events=events,
	)


def status_text(latest: FedExStatus) -> str | None:
	"""FedEx's words for the status, with the cause of an exception or a delay after them."""
	words = latest.description or latest.status_by_locale
	reason = next(
		(detail.reason_description for detail in latest.ancillary_details if detail.reason_description), None
	)

	return f"{words}: {reason}" if words and reason else words


def event_of(scan: FedExScanEvent) -> TrackingEvent:
	where = scan.scan_location
	place = (
		", ".join(filter(None, (where.city, where.state_or_province_code, where.country_code)))
		if where
		else ""
	)
	words = scan.event_description or ""

	return TrackingEvent(
		time=site_time(scan.date),
		place=place or None,
		description=f"{words}: {scan.exception_description}"
		if words and scan.exception_description
		else words,
		status=STATUSES.get(scan.derived_status_code or scan.event_type or "", TrackingStatus.UNKNOWN),
	)


def estimated(result: FedExTrackResult) -> str | None:
	"""The day FedEx expects to deliver, at the destination: its ESTIMATED_DELIVERY day, else the end of its delivery
	window. Only the day is given: FedEx writes a day as midnight, which another time zone would move to the day
	before."""
	window = result.estimated_delivery_time_window
	texts = [moment.date_time for moment in result.date_and_times if moment.type == "ESTIMATED_DELIVERY"]
	texts += [window.window.ends, window.window.begins] if window and window.window else []

	for text in filter(None, texts):
		try:
			return datetime.fromisoformat(text).date().isoformat()
		except ValueError:
			continue

	return None

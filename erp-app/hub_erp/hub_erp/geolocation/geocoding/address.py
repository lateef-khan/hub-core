# License: MIT
"""Each Address gets the point of its text (custom_fields.py). A save whose text changed asks for it (`queue_geocode`, the
Address `on_update` hook), and a merged job asks the provider (`geocode_address`), so a burst of saves makes no burst of
jobs and a provider that does not answer is tried again (shared/merged_jobs.py).

`geocoded_hash` is the hash of the text the point belongs to, so a save that changes only the phone asks nothing. A point
someone set by hand ("Set by hand") is never replaced.

When no address service answers, the merged job tries the Address again later, 4 times in all, and then gives up; the
daily `retry_missing_points` asks again for each Address whose point is not made for its text yet. While every service is
down (its circuit breaker is open, outages.py), no service is asked: the Address is left as it is, spends none of its
tries, and waits until the first service may answer again, so an outage in the middle of "Geocode all addresses" does
not fail the rest of the run.
"""

import hashlib

import frappe

from hub_erp.geolocation.geocoding.geocoder import geocode, has_geocoder
from hub_erp.geolocation.settings import read_settings
from hub_erp.geolocation.types.services_down import ServicesDown
from hub_erp.shared import merged_jobs
from hub_erp.shared.types.try_later import TryLater

ADDRESS = "Address"
TEXT_FIELDS = ("address_line1", "address_line2", "city", "county", "state", "pincode", "country")
FOUND = "Found"
NOT_FOUND = "Not found"
SET_BY_HAND = "Set by hand"

JOB = "hub_erp.geolocation.geocoding.address.geocode_address"
# The note of the daily retry: an Address the provider could not place is not asked again for the same text.
RETRY = "retry"
QUEUE = "default"


def address_text(address) -> str:
	"""The postal text a provider is asked for: the filled lines, in postal order."""
	return ", ".join(text for field in TEXT_FIELDS if (text := (address.get(field) or "").strip()))


def text_hash(text: str) -> str:
	return hashlib.sha256(text.encode()).hexdigest()[:32]


def queue_geocode(doc, method=None) -> None:
	"""Address `on_update`: asks for the point when the text changed since the last one."""
	if doc.get("geocode_status") == SET_BY_HAND:
		return

	if doc.get("geocoded_hash") == text_hash(address_text(doc)):
		return

	if not read_settings().geocode_addresses:
		return

	queue_addresses([doc.name])


def queue_addresses(names: list[str], note: str = "") -> None:
	merged_jobs.run_soon(JOB, names, QUEUE, note)


def retry_missing_points() -> None:
	"""Daily (`scheduler_events`): every Address goes to the merged job, which skips one whose point is made for its text
	(found or not found), so only an Address no service answered for is asked again."""
	if not read_settings().geocode_addresses:
		return

	queue_addresses(
		frappe.get_all(ADDRESS, filters={"geocode_status": ("!=", SET_BY_HAND)}, pluck="name"), RETRY
	)


def geocode_address(key: str, notes: list[str]) -> None:
	"""The merged job's work for one Address. When no service answers it raises, so the job tries the key again; when
	every service is down it raises `TryLater`, so the key waits and spends no try."""
	row = frappe.db.get_value(ADDRESS, key, [*TEXT_FIELDS, "geocode_status", "geocoded_hash"], as_dict=True)
	if not row or row.get("geocode_status") == SET_BY_HAND:
		return

	text = address_text(row)
	done = text_hash(text)
	# "Geocode all addresses" asks again for every Address; one that has the point of its text already is skipped. The
	# daily retry also skips one the provider could not place.
	status = row.get("geocode_status")
	if row.get("geocoded_hash") == done and (status == FOUND or (RETRY in notes and status == NOT_FOUND)):
		return

	if not text or not has_geocoder():
		return

	try:
		point = geocode(text)
	except ServicesDown as down:
		raise TryLater(down.seconds) from down

	frappe.db.set_value(
		ADDRESS,
		key,
		{
			"latitude": point.lat if point else 0,
			"longitude": point.lng if point else 0,
			"geocode_status": FOUND if point else NOT_FOUND,
			"geocoded_hash": done,
		},
		update_modified=False,
	)

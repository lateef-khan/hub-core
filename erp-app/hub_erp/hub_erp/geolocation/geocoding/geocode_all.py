# License: MIT
"""The "Geocode all addresses" button of Geolocation Settings: for a site that turns geocoding on with Addresses already
saved, or that changed its address services. Every Address goes to the same merged job a save uses
(address.py), which skips one that already has the point of its text."""

import frappe
from frappe import _

from hub_erp.geolocation.geocoding.address import ADDRESS, queue_addresses
from hub_erp.geolocation.geocoding.geocoder import has_geocoder
from hub_erp.geolocation.settings import SETTINGS

JOB = "hub_erp.geolocation.geocoding.geocode_all.queue_all_addresses"
JOB_ID = "hub_erp_geocode_all_addresses"


@frappe.whitelist()
def enqueue_geocode_all() -> None:
	frappe.has_permission(SETTINGS, "write", throw=True)
	if not has_geocoder():
		frappe.throw(_("Add an address service that geocodes to the Address services table first."))

	frappe.enqueue(JOB, queue="long", job_id=JOB_ID, deduplicate=True)


def queue_all_addresses() -> None:
	# The job skips an Address set by hand or already found, so each is only read there.
	queue_addresses(frappe.get_all(ADDRESS, pluck="name"))

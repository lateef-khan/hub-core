# License: MIT
"""The "Geocode all addresses" button of Geolocation Settings: for a site that turns geocoding on with Addresses already
saved, or that changed its provider. Every Address goes to the same merged job a save uses
(address.py), which skips one that already has the point of its text."""

import frappe
from frappe import _

from hub_erp.geocoding.address import ADDRESS, queue_addresses
from hub_erp.geocoding.settings import SETTINGS, read_settings

JOB = "hub_erp.geocoding.geocode_all.queue_all_addresses"
JOB_ID = "hub_erp_geocode_all_addresses"


@frappe.whitelist()
def enqueue_geocode_all() -> None:
	frappe.has_permission(SETTINGS, "write", throw=True)
	if not read_settings().provider:
		frappe.throw(_("Pick a Provider first."))

	frappe.enqueue(JOB, queue="long", job_id=JOB_ID, deduplicate=True)


def queue_all_addresses() -> None:
	# The job skips an Address set by hand or already found, so each is only read there.
	queue_addresses(frappe.get_all(ADDRESS, pluck="name"))

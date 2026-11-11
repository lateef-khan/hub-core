# License: MIT
"""The points of Addresses, for whatever is drawn at an Address: a visit, a contractor's home. The caller checks that the
user may read Addresses before it shows one."""

from collections.abc import Iterable

import frappe

from hub_erp.geolocation.types.point import Point

ADDRESS = "Address"


def points_of(addresses: Iterable[str | None]) -> dict[str, Point]:
	"""`{address: point}` for each of `addresses` that has a point, read at once."""
	names = sorted({name for name in addresses if name})
	if not names:
		return {}

	rows = frappe.get_all(ADDRESS, filters={"name": ("in", names)}, fields=["name", "latitude", "longitude"])

	# An Address with no point keeps 0, 0 in its Float fields; nothing Hub Core draws is at 0, 0.
	return {
		row.name: Point(float(row.latitude), float(row.longitude))
		for row in rows
		if row.latitude or row.longitude
	}

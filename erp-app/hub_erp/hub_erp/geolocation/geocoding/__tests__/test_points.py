# License: MIT
"""`points_of` reads the points of many Addresses at once. The points are the lab's (the maps design, section 5.1)."""

from types import SimpleNamespace
from unittest import mock

from hub_erp.geolocation.geocoding import points
from hub_erp.geolocation.types.point import Point

ADDRESSES = {
	"Stadium-Shipping": (40.0016458, -83.0197374),
	"Zoo-Shipping": (40.1562, -83.1179),
	"Nowhere-Shipping": (0.0, 0.0),
}


def get_all(doctype, filters, fields):
	return [
		SimpleNamespace(name=name, latitude=lat, longitude=lng)
		for name, (lat, lng) in ADDRESSES.items()
		if name in filters["name"][1]
	]


def test_each_address_with_a_point_gives_it_and_one_without_gives_none():
	with mock.patch.object(points, "frappe") as frappe:
		frappe.get_all.side_effect = get_all

		found = points.points_of(
			["Stadium-Shipping", "Zoo-Shipping", "Nowhere-Shipping", None, "Stadium-Shipping"]
		)

	assert found == {
		"Stadium-Shipping": Point(40.0016458, -83.0197374),
		"Zoo-Shipping": Point(40.1562, -83.1179),
	}
	frappe.get_all.assert_called_once()


def test_no_address_asks_nothing():
	with mock.patch.object(points, "frappe") as frappe:
		assert points.points_of([None, ""]) == {}

	frappe.get_all.assert_not_called()

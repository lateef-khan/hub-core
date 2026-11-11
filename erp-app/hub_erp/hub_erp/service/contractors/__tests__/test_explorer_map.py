# License: MIT
"""The map search of the Contractor Explorer, at its seam `explorer.page`: a Near place (a typed address or postal code, or the
visit Book visit picks for) gives each contractor its distance from there, and the list sorts by it.

The places are the lab's (the maps design, section 5.2): the visit at COSI, 333 W Broad St, Columbus, and four contractors
whose offices Geoapify placed. The distances are the ones the lab's SQL haversine gave for them: South 11.4 km, West 16.4 km,
East 17.2 km, North 20.6 km."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.geolocation.geocoding import points
from hub_erp.geolocation.types.service_error import ServiceError
from hub_erp.geolocation.types.point import Point
from hub_erp.service.contractors import explorer

COSI = Point(39.9596528, -83.0066678)
OFFICES = {
	"Lab Contractor North-Office": (40.1444123, -82.9824369),
	"Lab Contractor West-Office": (40.0729937, -83.1298753),
	"Lab Contractor East-Office": (39.9552835, -82.8054803),
	"Lab Contractor South-Office": (39.881998, -83.093899),
	"COSI-Billing": (COSI.lat, COSI.lng),
}
# The rule's order: North first, as it serves the postal prefix 432 of the visit.
CONTRACTORS = [
	"Lab Contractor North",
	"Lab Contractor West",
	"Lab Contractor East",
	"Lab Contractor South",
	"No Office Co",
]


def contractor_row(name):
	return {
		"key": name,
		"supplier": name,
		"supplier_name": name,
		"serves_area": name.endswith("North"),
		"missing_skills": "",
		"labor_pricing": "",
	}


class Doc(dict):
	__getattr__ = dict.get


@pytest.fixture
def site():
	frappe = mock.MagicMock()
	frappe.parse_json.side_effect = lambda value: value

	def get_all(doctype, filters=None, fields=None, **kw):
		if doctype == "Supplier":
			return [
				Doc(name=name, supplier_primary_address=f"{name}-Office" if name != "No Office Co" else None)
				for name in CONTRACTORS
				if name in filters["name"][1]
			]
		if doctype == "Address":
			return [
				Doc(name=name, latitude=lat, longitude=lng)
				for name, (lat, lng) in OFFICES.items()
				if name in filters["name"][1]
			]
		return []

	frappe.get_all.side_effect = get_all
	frappe.db.get_value.side_effect = lambda doctype, name, fields, as_dict=False: Doc(
		service_address="COSI-Billing", customer="COSI"
	)
	frappe.get_cached_doc.return_value = Doc(distance_unit="km")
	geocode = mock.MagicMock(
		side_effect=lambda text: {"333 W Broad St, Columbus": COSI, "43215": COSI}.get(text)
	)
	with (
		mock.patch.object(explorer, "frappe", frappe),
		mock.patch.object(points, "frappe", frappe),
		mock.patch.object(explorer.geolocation_settings, "frappe", frappe),
		mock.patch.object(explorer, "geocode_text", geocode),
		mock.patch.object(explorer, "flt", side_effect=lambda value: float(value or 0)),
		mock.patch.object(explorer, "cint", side_effect=lambda value: int(value or 0)),
		mock.patch.object(explorer, "settings") as settings,
		mock.patch.object(
			explorer, "contractor_rows", return_value=[contractor_row(name) for name in CONTRACTORS]
		),
	):
		settings.estimate_hours.return_value = 2
		settings.contractor_group.return_value = "Contractors"
		yield SimpleNamespace(frappe=frappe, geocode=geocode)


def page(sort_by=None, **filters):
	return explorer.page(explorer.parse_filters(filters), 0, None, sort_by, "asc")


def distances(listed):
	return {row["supplier"]: row["distance"] for row in listed["rows"]}


def test_a_typed_near_gives_each_contractor_its_distance_from_there_in_the_rules_order(site):
	listed = page(near="333 W Broad St, Columbus")

	assert [row["supplier"] for row in listed["rows"]] == CONTRACTORS
	assert distances(listed) == {
		"Lab Contractor North": 20.6,
		"Lab Contractor West": 16.4,
		"Lab Contractor East": 17.2,
		"Lab Contractor South": 11.4,
		"No Office Co": None,
	}
	assert (listed["origin"], listed["near_found"], listed["distance_unit"]) == (
		{"lat": COSI.lat, "lng": COSI.lng},
		True,
		"km",
	)


def test_the_list_sorts_by_distance_nearest_first_and_one_with_no_office_last(site):
	listed = page(sort_by="distance", near="43215")

	assert [row["supplier"] for row in listed["rows"]] == [
		"Lab Contractor South",
		"Lab Contractor West",
		"Lab Contractor East",
		"Lab Contractor North",
		"No Office Co",
	]


def test_with_no_near_typed_the_visit_book_visit_picks_for_is_the_near_place(site):
	listed = page(task="TASK-2026-00003")

	assert distances(listed)["Lab Contractor North"] == 20.6
	site.geocode.assert_not_called()


def test_a_visit_the_user_cannot_read_gives_no_near_place(site):
	site.frappe.has_permission.side_effect = lambda doctype, ptype, doc=None: doctype != "Task"

	listed = page(task="TASK-2026-00003")

	assert listed["origin"] is None
	assert set(distances(listed).values()) == {None}


def test_each_contractor_has_the_point_of_its_office_for_the_map(site):
	(north, *_others, nowhere) = page(near="43215")["rows"]

	assert (north["lat"], north["lng"]) == (40.1444123, -82.9824369)
	assert (nowhere["lat"], nowhere["lng"]) == (None, None)


def test_a_near_the_provider_cannot_place_says_so_and_narrows_nothing(site):
	listed = page(near="zzzz")

	assert (listed["origin"], listed["near_found"]) == (None, False)
	assert len(listed["rows"]) == len(CONTRACTORS)
	assert set(distances(listed).values()) == {None}


def test_a_provider_that_does_not_answer_is_a_near_not_found(site):
	site.geocode.side_effect = ServiceError("no network")

	assert page(near="43215")["near_found"] is False


def test_distances_are_in_miles_when_the_site_counts_in_miles(site):
	site.frappe.get_cached_doc.return_value = Doc(distance_unit="mi")

	listed = page(near="43215")

	# 11.4 km of the lab is 7.1 mi.
	assert (distances(listed)["Lab Contractor South"], listed["distance_unit"]) == (7.1, "mi")

# License: MIT
"""The straight-line distance between two points. The expected values are Rosetta Code's worked example of the haversine
formula (https://rosettacode.org/wiki/Haversine_formula): Nashville's airport (36.12, -86.67) to Los Angeles' (33.94,
-118.40) is 2886.44444283798329974715782394574671655 km on a sphere of the mean Earth radius, 6371 km. A mile is 1.609344 km
by definition."""

import pytest

from hub_erp.geolocation.types.point import Point
from hub_erp.service.contractors.utils.distance import distance

BNA = Point(36.12, -86.67)
LAX = Point(33.94, -118.40)
KM = 2886.44444283798329974715782394574671655


def test_the_distance_in_km_is_the_published_one():
	assert distance(BNA, LAX, "km") == pytest.approx(KM, abs=1e-6)


def test_the_distance_in_miles_is_the_same_distance_in_international_miles():
	assert distance(BNA, LAX, "mi") == pytest.approx(KM / 1.609344, abs=1e-6)


def test_the_distance_is_the_same_both_ways_and_nothing_from_a_point_to_itself():
	assert distance(LAX, BNA, "km") == pytest.approx(KM, abs=1e-6)
	assert distance(BNA, BNA, "km") == 0

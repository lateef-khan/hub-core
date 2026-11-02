# License: MIT

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import phone_visit as module
from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.coverage_answer import CoverageAnswer


def day_of(value):
	"""Frappe's `getdate` for the two shapes the tests give: a datetime, or the site's "YYYY-MM-DD HH:MM:SS"."""
	return value.date() if isinstance(value, datetime) else date.fromisoformat(str(value)[:10])


@pytest.fixture
def site():
	"""A site where the caller may read everything; a test names the DocTypes it may not in `site.denied`."""
	denied = set()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "address_line", return_value="418 Barton Springs Rd, Austin, TX 78704"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "getdate", side_effect=day_of),
		mock.patch.object(module, "cint", side_effect=int),
	):
		frappe.has_permission.side_effect = lambda doctype, ptype="read", doc=None: doctype not in denied
		frappe.throw.side_effect = RuntimeError
		yield SimpleNamespace(frappe=frappe, denied=denied)


@pytest.mark.parametrize(
	("start", "group"),
	[
		("2026-10-22 09:00:00", "today"),
		(datetime(2026, 10, 22, 23, 59), "today"),
		("2026-10-21 17:00:00", "earlier"),
		("2026-10-23 00:00:00", "later"),
		(None, "unscheduled"),
		("", "unscheduled"),
	],
)
def test_a_visit_is_in_the_group_of_the_day_it_is_planned_for(site, start, group):
	assert module.group_of(start, on_day="2026-10-22") == group


@pytest.mark.parametrize(
	("phone", "number"),
	[
		("+1 512 555 0142", "+15125550142"),
		("(512) 555-0142", "5125550142"),
		("  +44 20 7946 0958 ", "+442079460958"),
		("512.555.0142 ext. 9", "51255501429"),
		("call me", None),
		("", None),
		(None, None),
	],
)
def test_a_tel_link_has_the_digits_of_the_phone_and_a_leading_plus(phone, number):
	assert module.tel_number(phone) == number


def test_the_maps_link_is_googles_directions_url_with_the_address_in_one_line():
	assert module.maps_url("418 Barton Springs Rd,\n  Austin, TX 78704") == (
		"https://www.google.com/maps/dir/?api=1&destination=418%20Barton%20Springs%20Rd%2C%20Austin%2C%20TX%2078704"
	)


def test_the_maps_link_keeps_an_address_from_changing_the_url():
	url = module.maps_url("Unit #4 & 5, 1/2 Main St?x=1")
	assert (
		url
		== "https://www.google.com/maps/dir/?api=1&destination=Unit%20%234%20%26%205%2C%201%2F2%20Main%20St%3Fx%3D1"
	)


def test_there_is_no_maps_link_without_an_address():
	assert module.maps_url(None) is None
	assert module.maps_url("") is None


def test_the_hours_of_a_timer_are_the_time_between_its_start_and_its_end(site):
	assert module.hours_between(datetime(2026, 10, 22, 9, 0), datetime(2026, 10, 22, 10, 30)) == 1.5
	assert module.hours_between(datetime(2026, 10, 22, 9, 0, 0), datetime(2026, 10, 22, 9, 3, 15)) == 0.0542


def test_a_timer_that_ends_before_it_starts_is_refused(site):
	with pytest.raises(RuntimeError):
		module.hours_between(datetime(2026, 10, 22, 9, 0), datetime(2026, 10, 22, 8, 59))
	with pytest.raises(RuntimeError):
		module.hours_between(datetime(2026, 10, 22, 9, 0), datetime(2026, 10, 22, 9, 0))


def test_a_timer_longer_than_a_day_is_refused_so_one_left_running_overnight_is_not_billed(site):
	assert module.hours_between(datetime(2026, 10, 22, 9, 0), datetime(2026, 10, 23, 9, 0)) == 24
	with pytest.raises(RuntimeError):
		module.hours_between(datetime(2026, 10, 22, 9, 0), datetime(2026, 10, 23, 9, 1))


def test_a_signature_is_a_png_data_url_of_the_size_a_pad_makes(site):
	png = "data:image/png;base64,iVBORw0KGgo="
	assert module.checked_signature(png) == png
	with pytest.raises(RuntimeError):
		module.checked_signature("javascript:alert(1)")
	with pytest.raises(RuntimeError):
		module.checked_signature("data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=")
	with pytest.raises(RuntimeError):
		module.checked_signature("data:image/png;base64," + "A" * module.MAX_SIGNATURE_LENGTH)


class Row(dict):
	"""A row of `frappe.get_list`: a dict that reads as attributes too."""

	__getattr__ = dict.__getitem__


def row(**values):
	return Row(
		**{
			"name": "TASK-1",
			"customer": "Jane Alvarez",
			"service_address": "Jane-Shipping",
			"item_code": "F85",
			"warranty_claim": "WC-1",
			**values,
		}
	)


MOTOR_ONLY = CoverageAnswer(
	coverages=("WC-7",),
	components=(
		ComponentAnswer(component="Motor", covered_until=date(2027, 1, 1), covered=True, lifetime=False),
		ComponentAnswer(component="Deck", covered_until=date(2026, 1, 1), covered=False, lifetime=False),
	),
)


def test_a_listed_visit_has_the_names_the_technician_reads_and_what_the_claims_coverage_says(site):
	site.frappe.get_list.side_effect = [
		[("Jane Alvarez", "Jane A.")],
		[("F85", "SOLE F85 Treadmill")],
		[Row(name="WC-1", serial_no="SN-1", complaint_date=date(2026, 10, 21))],
	]

	with mock.patch.object(module.coverage, "resolve", return_value=MOTOR_ONLY) as resolve:
		(visit,) = module.describe_visits([row()])

	assert visit["customer_name"] == "Jane A."
	assert visit["item_name"] == "SOLE F85 Treadmill"
	assert visit["address"] == "418 Barton Springs Rd, Austin, TX 78704"
	resolve.assert_called_once_with("SN-1", date(2026, 10, 21))
	assert visit["components"] == [
		{"component": "Motor", "covered_until": "2027-01-01", "covered": 1, "lifetime": 0},
		{"component": "Deck", "covered_until": "2026-01-01", "covered": 0, "lifetime": 0},
	]


def test_a_listed_visit_falls_back_to_the_ids_and_has_no_coverage_for_what_the_caller_may_not_read(site):
	site.denied.update({"Customer", "Item", "Warranty Claim", "Address"})

	(visit,) = module.describe_visits([row()])

	assert (visit["customer_name"], visit["item_name"], visit["address"]) == ("Jane Alvarez", "F85", None)
	assert visit["components"] is None
	site.frappe.get_list.assert_not_called()


def test_a_visit_with_no_claim_has_no_coverage(site):
	site.frappe.get_list.side_effect = [[("Jane Alvarez", "Jane A.")], [("F85", "F85 Treadmill")]]

	(visit,) = module.describe_visits([row(warranty_claim=None)])

	assert visit["components"] is None


def test_a_claim_with_no_unit_has_no_components(site):
	claim = SimpleNamespace(serial_no=None, complaint_date=date(2026, 10, 21))
	with mock.patch.object(module.coverage, "resolve") as resolve:
		assert module.components_of(claim) == []
	resolve.assert_not_called()

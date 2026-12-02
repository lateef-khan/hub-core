# License: MIT

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.geolocation.types.point import Point
from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import FakeSite
from hub_erp.service import phone_visit as module
from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.coverage_answer import CoverageAnswer


def day_of(value):
	"""The framework's `getdate` for the two shapes the tests give: a datetime, or the site's "YYYY-MM-DD HH:MM:SS"."""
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
		frappe.has_permission.side_effect = lambda doctype, ptype="read", doc=None, throw=False: (
			doctype not in denied
		)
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


def test_a_listed_visit_has_the_point_of_its_service_address_for_the_map(site):
	site.frappe.get_list.side_effect = [[("Jane Alvarez", "Jane A.")], [("F85", "F85 Treadmill")], []]
	stadium = Point(40.0016458, -83.0197374)

	with mock.patch.object(module, "points_of", return_value={"Jane-Shipping": stadium}) as points_of:
		jane, unplaced = module.describe_visits([row(), row(name="TASK-2", service_address="Elsewhere")])

	assert (jane["lat"], jane["lng"], jane["label"]) == (40.0016458, -83.0197374, "Jane A.")
	assert (unplaced["lat"], unplaced["lng"]) == (None, None)
	assert set(points_of.call_args.args[0]) == {"Jane-Shipping", "Elsewhere"}


def test_a_caller_who_may_not_read_addresses_gets_no_point(site):
	site.denied.add("Address")

	with mock.patch.object(module, "points_of") as points_of:
		(visit,) = module.describe_visits([row(warranty_claim=None)])

	assert (visit["lat"], visit["lng"]) == (None, None)
	points_of.assert_not_called()


def test_a_visit_with_no_claim_has_no_coverage(site):
	site.frappe.get_list.side_effect = [[("Jane Alvarez", "Jane A.")], [("F85", "F85 Treadmill")]]

	(visit,) = module.describe_visits([row(warranty_claim=None)])

	assert visit["components"] is None


def test_a_claim_with_no_unit_has_no_components(site):
	claim = SimpleNamespace(serial_no=None, complaint_date=date(2026, 10, 21))
	with mock.patch.object(module.coverage, "resolve") as resolve:
		assert module.components_of(claim) == []
	resolve.assert_not_called()


def rows_of(count, first=0):
	return [row(name=f"TASK-{first + n}") for n in range(count)]


def test_no_search_leaves_the_assigned_jobs_as_they_are_and_asks_the_database_nothing(site):
	assert module.matching(["TASK-1", "TASK-2"], None) == ["TASK-1", "TASK-2"]
	assert module.matching(["TASK-1", "TASK-2"], "   ") == ["TASK-1", "TASK-2"]
	site.frappe.get_list.assert_not_called()


@pytest.fixture
def visits_site():
	"""Two assigned visits: TASK-1 of Peak Fitness Gym's unit F85-PK-0001, TASK-2 of Jane Alvarez's E35-JA-0007."""
	site = FakeSite()
	site.add("Task", "TASK-1", customer="CUST-0002", serial_no="F85-PK-0001", warranty_claim="WC-0011")
	site.add("Task", "TASK-2", customer="CUST-0001", serial_no="E35-JA-0007", warranty_claim="WC-0012")
	site.add("Customer", "CUST-0001", customer_name="Jane Alvarez")
	site.add("Customer", "CUST-0002", customer_name="Peak Fitness Gym")
	site.indexed("Customer", "CUST-0001", "Customer Name : Jane Alvarez")
	site.indexed("Customer", "CUST-0002", "Customer Name : Peak Fitness Gym")
	with site.serving(engine, module):
		yield site


@pytest.mark.parametrize(
	("search", "found"),
	[
		("E35", ["TASK-2"]),
		("WC-0011", ["TASK-1"]),
		("CUST-0001", ["TASK-2"]),
		("jane", ["TASK-2"]),
		("alvarez", ["TASK-2"]),
		("fitness gym", ["TASK-1"]),
		("TASK-1", ["TASK-1"]),
	],
)
def test_a_search_keeps_the_jobs_found_by_a_start_of_their_number_unit_claim_or_customer(
	visits_site, search, found
):
	assert module.matching(["TASK-1", "TASK-2"], search) == found


@pytest.mark.parametrize("search", ["JA-0007", "0011", "varez"])
def test_the_middle_of_a_serial_a_claim_or_a_name_keeps_no_job(visits_site, search):
	assert module.matching(["TASK-1", "TASK-2"], search) == []


def test_a_job_that_is_not_assigned_is_not_kept(visits_site):
	assert module.matching(["TASK-1"], "E35") == []


def test_a_caller_who_may_not_read_customers_finds_no_job_by_a_customers_name(visits_site):
	visits_site.denied.add("Customer")

	assert module.matching(["TASK-1", "TASK-2"], "jane") == []
	assert module.matching(["TASK-1", "TASK-2"], "E35") == ["TASK-2"]


def test_a_caller_with_no_assigned_jobs_has_no_open_jobs_and_no_finished_ones(site):
	site.frappe.get_all.return_value = []

	assert module.my_visits() == {"groups": []}
	assert module.done_visits() == {"visits": [], "has_more": False}
	site.frappe.get_list.assert_not_called()


def test_finished_jobs_come_a_page_at_a_time_and_say_when_there_are_more(site):
	site.frappe.get_all.return_value = ["TASK-1"]
	site.frappe.get_list.side_effect = [["TASK-1"], rows_of(module.PAGE_SIZE + 1)]

	with mock.patch.object(module, "describe_visits", side_effect=lambda rows: rows):
		page = module.done_visits(start="40")

	assert len(page["visits"]) == module.PAGE_SIZE
	assert page["has_more"] is True
	finished, listed = site.frappe.get_list.call_args_list
	assert finished.kwargs["filters"] == {"name": ("in", ["TASK-1"]), "status": ("in", module.DONE)}
	assert (listed.kwargs["limit_start"], listed.kwargs["limit_page_length"]) == (40, module.PAGE_SIZE + 1)
	assert listed.kwargs["order_by"] == "completed_on desc, name desc"


def test_the_last_page_of_finished_jobs_says_there_are_no_more(site):
	site.frappe.get_all.return_value = ["TASK-1"]
	site.frappe.get_list.side_effect = [["TASK-1"], rows_of(3)]

	with mock.patch.object(module, "describe_visits", side_effect=lambda rows: rows):
		page = module.done_visits(start=-5)

	assert (len(page["visits"]), page["has_more"]) == (3, False)
	assert site.frappe.get_list.call_args.kwargs["limit_start"] == 0


def test_finished_jobs_are_the_callers_own_by_assign_to(site):
	site.frappe.session.user = "dan@example.com"
	site.frappe.get_all.return_value = []

	module.done_visits()

	filters = site.frappe.get_all.call_args_list[0].kwargs["filters"]
	assert filters["allocated_to"] == "dan@example.com"
	assert filters["status"] == ("in", ("Open", "Closed"))


def test_a_job_the_office_took_away_is_in_done_as_cancelled_with_no_customer_or_unit(site):
	# The caller's ToDos: TASK-1 is still theirs (finished), TASK-2 and TASK-3 are Cancelled, and TASK-3 was given back.
	site.frappe.get_all.side_effect = [["TASK-1", "TASK-3"], ["TASK-2", "TASK-3"]]
	site.frappe.get_list.side_effect = [
		["TASK-1"],
		[row(name="TASK-1"), row(name="TASK-2", status="Open", customer="Jane Alvarez")],
	]
	cards = {
		"TASK-1": {"name": "TASK-1", "status": "Completed", "customer_name": "Jane A.", "serial_no": "SN-1"},
		"TASK-2": {"name": "TASK-2", "status": "Open", "customer_name": "Jane A.", "serial_no": "SN-1"},
	}

	with mock.patch.object(
		module, "describe_visits", side_effect=lambda rows: [cards[r["name"]] for r in rows]
	):
		page = module.done_visits()

	_finished, listed = site.frappe.get_list.call_args_list
	assert listed.kwargs["filters"] == {"name": ("in", ["TASK-1", "TASK-2"])}
	done, taken = page["visits"]
	assert done == cards["TASK-1"]
	assert (taken["name"], taken["status"]) == ("TASK-2", "Cancelled")
	assert (taken["customer_name"], taken["address"], taken["serial_no"]) == (None, None, None)
	assert (taken["lat"], taken["lng"]) == (None, None)


@pytest.mark.parametrize(
	("statuses", "taken"),
	[
		(["Cancelled"], True),
		(["Cancelled", "Open"], False),
		(["Cancelled", "Closed"], False),
		(["Open"], False),
		([], False),
	],
)
def test_a_job_is_taken_away_only_when_the_callers_assignment_is_cancelled_and_none_is_live(
	site, statuses, taken
):
	site.frappe.get_all.return_value = statuses

	assert module.taken_away("TASK-1") is taken


def test_the_visit_screen_of_a_job_taken_away_shows_cancelled_and_nothing_of_the_customer(site):
	doc = SimpleNamespace(
		name="TASK-1", subject="Service visit", exp_start_date=None, exp_end_date=None, item_code="F85"
	)
	site.frappe.db.get_value.return_value = "SOLE F85 Treadmill"

	with (
		mock.patch.object(module, "visit_of", return_value=doc),
		mock.patch.object(module, "taken_away", return_value=True),
	):
		visit = module.get_visit("TASK-1")

	assert (visit["status"], visit["is_done"], visit["can_write"], visit["details_hidden"]) == (
		"Cancelled",
		True,
		False,
		True,
	)
	assert visit["item_name"] == "SOLE F85 Treadmill"
	for hidden in (
		"customer_name",
		"phone",
		"tel",
		"address",
		"maps_url",
		"lat",
		"lng",
		"serial_no",
		"warranty_claim",
	):
		assert visit[hidden] is None
	assert (visit["problem"], visit["parts"]) == ("", [])


def test_a_job_taken_away_may_not_be_started_or_completed(site):
	site.frappe.get_doc.return_value = mock.MagicMock(warranty_claim="WC-1", maintenance_schedule_detail=None)

	with mock.patch.object(module, "taken_away", return_value=True), pytest.raises(RuntimeError):
		module.visit_of("TASK-1", "write")
	with mock.patch.object(module, "taken_away", return_value=True):
		assert module.visit_of("TASK-1", "read").warranty_claim == "WC-1"

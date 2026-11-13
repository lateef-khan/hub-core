# License: MIT
"""The calls of a contractor user. The rights are the point: each call is tried as a person with no contractor, as a
contractor with another company's job, and as a contractor with their own, on a small fake database."""

import re
import sqlite3
from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.geolocation.geocoding import points
from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import Condition, Query, QueryBuilder, full_text_match, like
from hub_erp.service import field_jobs
from hub_erp.service.contractors import contractor_user, finish_rules
from hub_erp.service.contractors import portal as module

PNG_SIGNATURE = "data:image/png;base64,iVBORw0KGgo="
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"


class Denied(Exception):
	pass


class Invalid(Exception):
	pass


class Missing(Exception):
	pass


def throw(message, exc=Exception):
	raise exc(message)


class Row(dict):
	"""A row of `frappe.get_all`: a dict that reads as attributes too."""

	__getattr__ = dict.__getitem__


def task(name, contractor="Acme Repair", status="Open", **values):
	defaults = {
		"name": name,
		"subject": f"Service visit {name}",
		"status": status,
		"contractor": contractor,
		"customer": "CUST-1",
		"service_address": "ADDR-1",
		"serial_no": "SN-1",
		"item_code": "F85",
		"warranty_claim": "WC-1",
		"maintenance_schedule_detail": None,
		"description": "Belt slips",
		"exp_start_date": "2026-10-22 09:00:00",
		"exp_end_date": "2026-10-22 11:00:00",
		"completion_status": None,
		"completed_on": None,
		"review_date": None,
		"review_note": None,
		"work_done": None,
		"signed_by": None,
		"customer_signature": None,
		"contractor_hours": None,
		"other_parts_used": None,
		"customer_not_present": 0,
		"not_present_reason": None,
	}
	return Row({**defaults, **values})


def accepted(name, contractor, **values):
	"""An Accepted Assignment Offer of the Task `name` to a contractor: an Accept, or the office's Book visit
	(`offers.record_booking`)."""
	return Row(
		reference_doctype="Task",
		reference_name=name,
		party_type="Supplier",
		party=contractor,
		status="Accepted",
		**values,
	)


def run_sql(tables, query, values):
	"""Runs `query` as `frappe.db.sql` would, on an SQLite copy of the Tasks and Assignment Offers. A tuple value expands
	to a list, as the MariaDB driver does."""
	params = []

	def place(found):
		value = values[found.group(1)]
		if isinstance(value, tuple):
			params.extend(value)
			return "(" + ",".join("?" * len(value)) + ")"
		params.append(value)
		return "?"

	db = sqlite3.connect(":memory:")
	db.execute("create table `tabTask` (name, contractor, warranty_claim, maintenance_schedule_detail)")
	db.execute(
		"create table `tabAssignment Offer` (reference_doctype, reference_name, party_type, party, status)"
	)
	db.executemany(
		"insert into `tabTask` values (?, ?, ?, ?)",
		[
			(r["name"], r["contractor"], r["warranty_claim"], r["maintenance_schedule_detail"])
			for r in tables["Task"]
		],
	)
	db.executemany(
		"insert into `tabAssignment Offer` values (?, ?, ?, ?, ?)",
		[
			(r["reference_doctype"], r["reference_name"], r["party_type"], r["party"], r["status"])
			for r in tables["Assignment Offer"]
		],
	)
	return db.execute(re.sub(r"%\((\w+)\)s", place, query), params).fetchall()


def matches(row, filters):
	"""Whether `row` passes `filters`: a dict, or filter rows `[doctype, field, operator, value]` and the query builder's
	conditions the engine adds."""
	if not isinstance(filters, dict) and not all(
		each.holds(row) for each in filters if isinstance(each, Condition)
	):
		return False

	pairs = (
		filters.items()
		if isinstance(filters, dict)
		else [(each[1], (each[2], each[3])) for each in filters if not isinstance(each, Condition)]
	)
	for field, wanted in pairs:
		have = row.get(field)
		if isinstance(wanted, tuple):
			operator, operand = wanted
			if operator == "is":
				if (operand == "set") != bool(have):
					return False
			elif operator == "like":
				if not like(have, operand):
					return False
			elif (operator == "in") != (have in operand):
				return False
		elif have != wanted:
			return False
	return True


@pytest.fixture
def site():
	"""Acme Repair is the person's contractor. T1 is Acme's open job, T2 its finished one, T3 is Bolt Service's, T4 is Acme's
		cancelled one, and T5 the office booked for Acme with Book visit and then booked for Bolt Service. Each booking left an
	Accepted offer. `site.tables` is the fake database."""
	tables = {
		"Task": [
			task("T1"),
			task("T2", status="Completed", completion_status="Fully Completed", completed_on="2026-10-21"),
			task("T3", contractor="Bolt Service"),
			task("T4", status="Cancelled"),
			task("T5", contractor="Bolt Service"),
		],
		"Assignment Offer": [
			accepted("T1", "Acme Repair"),
			accepted("T3", "Bolt Service"),
			accepted("T5", "Acme Repair"),
			accepted("T5", "Bolt Service"),
		],
		"Customer": [Row(name="CUST-1", customer_name="Jane Alvarez", mobile_no="+1 512 555 0142")],
		"Item": [Row(name="F85", item_name="SOLE F85 Treadmill")],
		# The point the job's Address has stored (geolocation/geocoding/).
		"Address": [Row(name="ADDR-1", latitude=30.2610, longitude=-97.7514)],
		"File": [],
	}
	claim = Row(
		name="WC-1",
		complaint="<p>The belt slips under load.</p>",
		parts=[
			Row(
				name="row-1",
				action="Add",
				item_code="BELT",
				item_name="Belt",
				qty=1,
				installed=0,
				task=None,
				covered=1,
			),
			Row(
				name="row-2",
				action="Add",
				item_code="MOTOR",
				item_name="Motor",
				qty=1,
				installed=0,
				task="T1",
				covered=0,
			),
			Row(
				name="row-3",
				action="Add",
				item_code="FAN",
				item_name="Fan",
				qty=1,
				installed=0,
				task="T9",
				covered=0,
			),
		],
	)

	def get_all(
		doctype, filters=None, fields=None, pluck=None, as_list=False, limit_start=0, run=True, **kwargs
	):
		rows = [row for row in tables[doctype] if matches(row, filters or {})]
		if not run:
			return Query(lambda: [row.get((fields or ["name"])[0]) for row in rows])
		rows = (
			rows[limit_start : limit_start + kwargs["limit_page_length"]]
			if "limit_page_length" in kwargs
			else rows
		)
		if pluck:
			return [row[pluck] for row in rows]
		if as_list:
			return [tuple(row[field] for field in fields) for row in rows]
		return rows

	def get_value(doctype, name, fields, as_dict=False, **kwargs):
		found = next(
			(
				row
				for row in tables.get(doctype, [])
				if (matches(row, name) if isinstance(name, dict) else row["name"] == name)
			),
			None,
		)
		if not found:
			return None
		if isinstance(fields, str):
			return found[fields]
		return (
			Row({field: found.get(field) for field in fields}) if as_dict else tuple(found[f] for f in fields)
		)

	made = mock.MagicMock()

	def get_doc(doctype, name=None):
		if isinstance(doctype, dict):
			return made
		if doctype == "Warranty Claim":
			return claim
		doc = next(row for row in tables[doctype] if row["name"] == name)
		return SimpleNamespace(**doc, get=doc.get)

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(contractor_user, "frappe", frappe),
		mock.patch.object(points, "frappe", frappe),
		mock.patch.object(engine, "frappe", frappe),
		mock.patch.object(engine, "Match", full_text_match),
		mock.patch.object(field_jobs, "frappe", frappe),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(field_jobs, "_", side_effect=lambda text: text),
		mock.patch.object(finish_rules, "_", side_effect=lambda text: text),
		mock.patch.object(module, "cint", side_effect=lambda value: int(value or 0)),
		mock.patch.object(module, "flt", side_effect=lambda value: float(value or 0)),
		mock.patch.object(
			module, "strip_html_tags", side_effect=lambda text: text.replace("<p>", "").replace("</p>", "")
		),
		mock.patch.object(module, "address_line", return_value="418 Barton Springs Rd, Austin, TX 78704"),
		mock.patch.object(module, "hook_flag", return_value=False) as hook,
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value)[:10])),
		mock.patch.object(module, "today", return_value="2026-11-03"),
		mock.patch.object(module.phone_visit, "group_of", return_value="today"),
		mock.patch.object(contractor_user, "contractors_of", return_value=["Acme Repair"]) as companies,
	):
		frappe.PermissionError = Denied
		frappe.ValidationError = Invalid
		frappe.MandatoryError = Missing
		frappe.throw.side_effect = throw
		frappe.session.user = "sam@acme.example"
		frappe.get_all.side_effect = get_all
		frappe.db.get_value.side_effect = get_value
		frappe.get_doc.side_effect = get_doc
		frappe.qb = QueryBuilder(lambda table: [] if table == "__global_search" else tables.get(table, []))
		# Global Search holds nothing here: the search finds by the start of a value.
		frappe.db.sql.side_effect = lambda query, values, as_dict=False: (
			[] if "__global_search" in query else run_sql(tables, query, values)
		)
		frappe.parse_json.side_effect = lambda value: value
		yield SimpleNamespace(
			frappe=frappe, tables=tables, claim=claim, companies=companies, hide_hours=hook, made=made
		)


def names(cards):
	return [card["name"] for card in cards]


# Who may call


CALLS = {
	"my_visits": lambda: module.my_visits(),
	"done_visits": lambda: module.done_visits(),
	"get_visit": lambda: module.get_visit("T1"),
	"plan_visit": lambda: module.plan_visit("T1", "2026-11-10"),
	"finish_visit": lambda: module.finish_visit("T1", "Fully Completed", "Replaced the belt"),
	"upload_photo": lambda: module.upload_photo("T1"),
	"delete_photo": lambda: module.delete_photo("T1", "FILE-1"),
}


@pytest.mark.parametrize("call", CALLS)
def test_a_person_who_is_no_contractor_user_is_refused_by_every_call_before_any_job_is_read(site, call):
	"""A Customer, a Supplier that is no contractor, a contractor whose Supplier was disabled or moved out of the group,
	and one who was taken out of the Portal Users all have no contractors."""
	site.companies.return_value = []

	with pytest.raises(Denied):
		CALLS[call]()

	site.frappe.get_all.assert_not_called()
	site.frappe.get_doc.assert_not_called()
	site.frappe.db.get_value.assert_not_called()


@pytest.mark.parametrize("call", ["get_visit", "plan_visit", "finish_visit", "upload_photo", "delete_photo"])
@pytest.mark.parametrize("job", ["T3", "T-NOT-THERE"])
def test_a_job_of_another_company_and_a_job_that_is_not_there_get_the_same_refusal(site, call, job):
	calls = {
		"get_visit": lambda: module.get_visit(job),
		"plan_visit": lambda: module.plan_visit(job, "2026-11-10"),
		"finish_visit": lambda: module.finish_visit(job, "Fully Completed", "Replaced the belt"),
		"upload_photo": lambda: module.upload_photo(job),
		"delete_photo": lambda: module.delete_photo(job, "FILE-1"),
	}

	with pytest.raises(Denied, match="This job is not yours."):
		calls[call]()

	site.frappe.get_doc.assert_not_called()


def test_a_task_that_is_not_a_visit_is_not_a_job(site):
	site.tables["Task"].append(task("T6", warranty_claim=None))

	with pytest.raises(Denied):
		module.get_visit("T6")


def test_a_contractor_user_may_ask_for_the_list_of_one_of_their_own_companies_only(site):
	with pytest.raises(Denied):
		module.my_visits(company="Bolt Service")
	with pytest.raises(Denied):
		module.done_visits(company="Bolt Service")


# The lists


def test_the_open_jobs_are_those_of_the_callers_contractor_with_the_customer_the_address_and_the_company(
	site,
):
	listed = module.my_visits()

	(group,) = listed["groups"]
	assert group["key"] == "today"
	(card,) = group["visits"]
	assert (card["name"], card["company"], card["status"]) == ("T1", "Acme Repair", "Open")
	assert (card["customer_name"], card["address"]) == (
		"Jane Alvarez",
		"418 Barton Springs Rd, Austin, TX 78704",
	)
	assert (card["item_name"], card["serial_no"]) == ("SOLE F85 Treadmill", "SN-1")


def test_an_open_job_has_the_point_of_its_address_for_the_map(site):
	(group,) = module.my_visits()["groups"]
	(card,) = group["visits"]

	assert (card["lat"], card["lng"], card["label"]) == (30.2610, -97.7514, "Jane Alvarez")
	assert (module.get_visit("T1")["lat"], module.get_visit("T1")["lng"]) == (30.2610, -97.7514)


def test_a_finished_cancelled_or_lost_job_has_no_point_as_it_has_no_address(site):
	for card in module.done_visits()["visits"]:
		assert (card["lat"], card["lng"]) == (None, None)
	assert (module.get_visit("T2")["lat"], module.get_visit("T2")["lng"]) == (None, None)


def test_a_person_in_two_contractors_has_one_list_with_a_company_on_each_card_and_may_filter_by_company(site):
	site.companies.return_value = ["Acme Repair", "Bolt Service"]

	both = [card for group in module.my_visits()["groups"] for card in group["visits"]]
	one = [card for group in module.my_visits(company="Bolt Service")["groups"] for card in group["visits"]]

	assert [(card["name"], card["company"]) for card in both] == [
		("T1", "Acme Repair"),
		("T3", "Bolt Service"),
		("T5", "Bolt Service"),
	]
	assert [(card["name"], card["company"]) for card in one] == [
		("T3", "Bolt Service"),
		("T5", "Bolt Service"),
	]


def test_the_done_list_has_the_finished_and_the_cancelled_jobs_and_the_job_taken_away(site):
	listed = module.done_visits()

	assert names(listed["visits"]) == ["T2", "T4", "T5"]
	assert listed["has_more"] is False


def test_a_finished_or_cancelled_job_stays_in_done_with_its_number_and_date_and_no_customer_details(site):
	finished, cancelled, _lost = module.done_visits()["visits"]

	assert (finished["name"], finished["completed_on"], finished["completion_status"]) == (
		"T2",
		"2026-10-21",
		"Fully Completed",
	)
	for card in (finished, cancelled):
		assert (card["customer_name"], card["address"]) == (None, None)
		assert card["company"] == "Acme Repair"
	assert cancelled["status"] == "Cancelled"


def test_a_job_taken_away_shows_as_cancelled_in_done_with_nothing_of_the_customer_or_the_unit(site):
	*_others, lost = module.done_visits()["visits"]

	assert (lost["name"], lost["status"], lost["company"]) == ("T5", "Cancelled", "Acme Repair")
	assert (lost["customer_name"], lost["address"], lost["serial_no"]) == (None, None, None)
	assert (lost["completion_status"], lost["completed_on"]) == (None, None)


def test_a_job_the_company_still_has_is_not_taken_away_even_when_another_company_had_it_once(site):
	# Bolt Service has T3 and T5: for a person of Acme Repair only, T3 is nobody's business.
	assert "T3" not in names(module.done_visits()["visits"])
	assert module.taken_away(["Acme Repair"]) == {"T5": "Acme Repair"}


def test_a_person_in_both_companies_does_not_see_a_job_as_taken_away_when_their_other_company_has_it(site):
	assert module.taken_away(["Acme Repair", "Bolt Service"]) == {}


def test_a_job_the_office_gave_back_to_the_company_is_its_own_again(site):
	site.tables["Task"][4]["contractor"] = "Acme Repair"

	assert module.taken_away(["Acme Repair"]) == {}
	assert module.get_visit("T5")["status"] == "Open"


def test_an_accepted_job_the_office_left_with_no_contractor_is_cancelled_in_done(site):
	site.tables["Task"].append(task("T6", contractor=None))
	site.tables["Assignment Offer"].append(accepted("T6", "Acme Repair"))

	*_others, lost = module.done_visits()["visits"]

	assert (lost["name"], lost["status"], lost["company"]) == ("T6", "Cancelled", "Acme Repair")


def test_a_staff_technicians_visit_never_shows_for_a_contractor_user(site):
	site.tables["Task"].append(task("T8", contractor=None))

	open_jobs = [card for group in module.my_visits()["groups"] for card in group["visits"]]
	assert "T8" not in names(open_jobs) + names(module.done_visits()["visits"])
	with pytest.raises(Denied):
		module.get_visit("T8")


def test_the_done_list_comes_a_page_at_a_time(site):
	site.tables["Task"] += [
		task(f"D{n}", status="Completed", completion_status="Fully Completed") for n in range(25)
	]

	first = module.done_visits()
	second = module.done_visits(start=20)

	assert (len(first["visits"]), first["has_more"]) == (20, True)
	assert second["has_more"] is False
	assert len(second["visits"]) == 28 - 20


@pytest.mark.parametrize("search", ["jane", "Jane Alv", "CUST-1", "SN-1", "WC-1", "T1"])
def test_a_search_finds_an_open_job_by_the_start_of_its_customers_name_customer_serial_claim_or_number(
	site, search
):
	assert names(module.my_visits(search=search)["groups"][0]["visits"]) == ["T1"]


@pytest.mark.parametrize("search", ["alvarez", "N-1", "C-1"])
def test_the_middle_of_a_value_finds_no_open_job(site, search):
	assert module.my_visits(search=search) == {"groups": []}


def test_a_search_of_the_done_list_cannot_find_a_job_by_its_hidden_customer(site):
	assert names(module.done_visits(search="jane")["visits"]) == []
	assert names(module.done_visits(search="CUST-1")["visits"]) == []


def test_a_search_of_the_done_list_does_not_show_the_job_taken_away(site):
	assert names(module.done_visits(search="SN-1")["visits"]) == ["T2", "T4"]
	assert names(module.done_visits()["visits"]) == ["T2", "T4", "T5"]


# One job


def test_an_open_job_shows_the_customer_the_phone_the_address_the_problem_and_the_parts_it_may_show(site):
	visit = module.get_visit("T1")

	assert (visit["company"], visit["status"], visit["is_done"], visit["can_finish"]) == (
		"Acme Repair",
		"Open",
		False,
		True,
	)
	assert (visit["customer_name"], visit["phone"], visit["tel"]) == (
		"Jane Alvarez",
		"+1 512 555 0142",
		"+15125550142",
	)
	assert visit["address"] == "418 Barton Springs Rd, Austin, TX 78704"
	assert visit["maps_url"].startswith("https://www.google.com/maps/dir/")
	assert visit["problem"] == "The belt slips under load."
	# The part of another visit is not shown, and nothing says whether a part is covered.
	assert [part["name"] for part in visit["parts"]] == ["row-1", "row-2"]
	assert all("covered" not in part for part in visit["parts"])
	assert (visit["show_hours"], visit["max_photos"]) == (True, 10)


def test_a_finished_job_has_no_customer_name_phone_or_address_but_keeps_what_the_contractor_wrote(site):
	site.tables["Task"][1].update(work_done="Replaced the belt", contractor_hours=1.5)

	visit = module.get_visit("T2")

	assert (visit["customer_name"], visit["phone"], visit["tel"], visit["address"], visit["maps_url"]) == (
		None,
		None,
		None,
		None,
		None,
	)
	assert (visit["details_hidden"], visit["is_done"], visit["can_finish"]) == (True, True, False)
	assert (visit["work_done"], visit["hours"]) == ("Replaced the belt", 1.5)


def test_a_cancelled_job_has_no_customer_details_either(site):
	visit = module.get_visit("T4")

	assert (visit["status"], visit["customer_name"], visit["address"], visit["is_done"]) == (
		"Cancelled",
		None,
		None,
		True,
	)


def test_a_job_booked_for_the_company_then_booked_for_another_is_cancelled_and_cannot_be_finished_or_changed(
	site,
):
	visit = module.get_visit("T5")

	assert (visit["status"], visit["company"], visit["is_done"], visit["can_finish"]) == (
		"Cancelled",
		"Acme Repair",
		True,
		False,
	)
	assert (visit["customer_name"], visit["phone"], visit["address"], visit["serial_no"]) == (
		None,
		None,
		None,
		None,
	)
	assert (visit["problem"], visit["parts"], visit["photos"]) == ("", [], [])
	for call in (
		lambda: module.finish_visit("T5", "Fully Completed", "Replaced the belt"),
		lambda: module.upload_photo("T5"),
		lambda: module.delete_photo("T5", "FILE-1"),
	):
		with pytest.raises(Denied):
			call()


def test_the_phone_comes_from_the_primary_contact_when_the_customer_has_none(site):
	site.tables["Customer"][0].update(mobile_no=None, customer_primary_contact="Jane-Contact")
	site.tables["Contact"] = [Row(name="Jane-Contact", mobile_no=None, phone="512 555 0199")]

	assert module.get_visit("T1")["phone"] == "512 555 0199"


def test_the_hours_field_is_off_when_the_company_app_hides_it(site):
	site.hide_hours.return_value = True

	assert module.get_visit("T1")["show_hours"] is False
	site.hide_hours.assert_called_with("hub_erp_hide_contractor_hours")


# Finish


def open_doc():
	doc = mock.MagicMock(
		status="Open",
		warranty_claim="WC-1",
		maintenance_schedule_detail=None,
		contractor="Acme Repair",
		review_date=None,
		customer_signature=None,
	)
	doc.name = "T1"
	return doc


def planned(day, **fields):
	"""Plans T1 for `day`: `fields` are what the Task already holds. Returns the Task the call saved."""
	doc = open_doc()
	doc.exp_start_date = fields.get("exp_start_date")
	doc.exp_end_date = fields.get("exp_end_date")
	with (
		mock.patch.object(module, "open_job", return_value=doc),
		mock.patch.object(module, "get_visit", return_value={"name": "T1"}) as shown,
	):
		result = module.plan_visit("T1", day)

	shown.assert_called_once_with("T1")
	assert result == {"name": "T1"}
	return doc


def test_the_contractor_plans_the_day_and_the_call_saves_as_the_person_with_the_check_skipped(site):
	doc = planned("2026-11-10", exp_start_date="2026-11-04 09:00:00", exp_end_date="2026-11-12 11:00:00")

	assert doc.exp_start_date == date(2026, 11, 10)
	assert doc.exp_end_date == "2026-11-12 11:00:00"
	doc.save.assert_called_once_with(ignore_permissions=True)


def test_a_planned_end_before_the_new_day_is_cleared_since_the_task_refuses_an_end_before_its_start(site):
	doc = planned("2026-11-10", exp_end_date="2026-11-06 11:00:00")

	assert doc.exp_end_date is None


def test_today_may_be_planned_and_a_day_that_has_passed_may_not(site):
	assert planned("2026-11-03").exp_start_date == date(2026, 11, 3)

	doc = open_doc()
	with (
		mock.patch.object(module, "open_job", return_value=doc),
		pytest.raises(Invalid, match="Pick today or a later day."),
	):
		module.plan_visit("T1", "2026-11-02")

	doc.save.assert_not_called()


def finish(site, **values):
	"""Finishes T1 with a complete form, `values` changing it. Returns the Task the call saved."""
	doc = open_doc()
	asked = {
		"task": "T1",
		"completion_status": "Fully Completed",
		"work_done": "Replaced the belt",
		"hours": 1.5,
		"parts_installed": ["row-1"],
		"other_parts_used": "Two screws",
		"signed_by": "Jane Alvarez",
		"signature": PNG_SIGNATURE,
		**values,
	}
	with (
		mock.patch.object(module, "open_job", return_value=doc) as opened,
		mock.patch.object(module, "get_visit", return_value={"name": "T1"}) as shown,
	):
		result = module.finish_visit(**asked)

	opened.assert_called_once_with("T1")
	shown.assert_called_once_with("T1")
	assert result == {"name": "T1"}
	return doc


def test_finishing_a_job_sends_it_to_review_with_what_the_form_says_and_saves_as_the_person_with_the_check_skipped(
	site,
):
	doc = finish(site)

	doc.update.assert_called_once_with(
		{
			"status": "Pending Review",
			"completion_status": "Fully Completed",
			"work_done": "Replaced the belt",
			"other_parts_used": "Two screws",
			"customer_not_present": 0,
			"not_present_reason": None,
			"signed_by": "Jane Alvarez",
			"customer_signature": PNG_SIGNATURE,
			"contractor_hours": 1.5,
			"completed_on": date(2026, 11, 3),
			"review_date": date(2026, 11, 6),
			"review_note": None,
		}
	)
	doc.save.assert_called_once_with(ignore_permissions=True)


def test_finishing_ticks_the_installed_parts_on_the_claim_and_unticks_the_others(site):
	finish(site, parts_installed=["row-1"])

	written = {call.args[1]: call.args[3] for call in site.frappe.db.set_value.call_args_list}
	assert written == {"row-1": 1, "row-2": 0}
	assert all(call.args[:3][0] == "Warranty Claim Part" for call in site.frappe.db.set_value.call_args_list)


def test_a_part_that_is_not_on_the_job_is_refused_and_nothing_is_saved(site):
	doc = open_doc()

	with (
		mock.patch.object(module, "open_job", return_value=doc),
		pytest.raises(Invalid, match="not on this job"),
	):
		module.finish_visit(
			"T1",
			"Fully Completed",
			"Done",
			hours=1,
			parts_installed=["row-3"],
			signed_by="J",
			signature=PNG_SIGNATURE,
		)

	doc.save.assert_not_called()
	site.frappe.db.set_value.assert_not_called()


@pytest.mark.parametrize(
	("values", "error", "problem"),
	[
		({"completion_status": ""}, Missing, "Say how the job ended"),
		({"completion_status": "Cancelled"}, Missing, "Say how the job ended"),
		({"work_done": "   "}, Missing, "Write what was done."),
		({"work_done": None}, Missing, "Write what was done."),
		({"hours": None}, Invalid, "Hours on site"),
		({"hours": 0}, Invalid, "Hours on site"),
		({"hours": 25}, Invalid, "Hours on site"),
		({"hours": 1.3}, Invalid, "Hours on site"),
		({"signed_by": ""}, Invalid, "Write the customer's name."),
		({"signature": ""}, Invalid, "The customer must sign."),
		(
			{"customer_not_present": 1, "not_present_reason": " "},
			Invalid,
			"Say why the customer was not there.",
		),
	],
)
def test_the_form_is_refused_until_how_it_ended_what_was_done_the_hours_and_the_signature_are_right(
	site, values, error, problem
):
	doc = open_doc()
	asked = {
		"task": "T1",
		"completion_status": "Fully Completed",
		"work_done": "Replaced the belt",
		"hours": 1,
		"signed_by": "Jane Alvarez",
		"signature": PNG_SIGNATURE,
		**values,
	}

	with mock.patch.object(module, "open_job", return_value=doc), pytest.raises(error, match=problem):
		module.finish_visit(**asked)

	doc.save.assert_not_called()


def test_a_customer_who_was_not_there_needs_no_name_and_no_signature_and_none_is_kept(site):
	doc = finish(
		site,
		customer_not_present=1,
		not_present_reason="Left the key with a neighbour",
		signed_by="Someone",
		signature=PNG_SIGNATURE,
	)

	saved = doc.update.call_args.args[0]
	assert (saved["customer_not_present"], saved["not_present_reason"]) == (
		1,
		"Left the key with a neighbour",
	)
	assert (saved["signed_by"], saved["customer_signature"]) == (None, None)


def test_hours_are_neither_asked_for_nor_written_when_the_company_app_hides_them(site):
	site.hide_hours.return_value = True

	doc = finish(site, hours=None)

	assert "contractor_hours" not in doc.update.call_args.args[0]


def test_a_finished_job_is_locked(site):
	with pytest.raises(Invalid, match="already finished"):
		module.finish_visit("T2", "Fully Completed", "Replaced the belt", hours=1)


# A finished job waits for the office's review


def add_waiting_jobs(site):
	"""T7 is Pending Review. T9 was too, and ERPNext's daily job has turned it Overdue since: it still has its Review Date."""
	site.tables["Task"] += [
		task(
			"T7",
			status="Pending Review",
			completion_status="Fully Completed",
			work_done="Replaced the belt",
			completed_on="2026-11-02",
			review_date="2026-11-05",
		),
		task("T9", status="Overdue", completed_on="2026-10-27", review_date="2026-10-30"),
	]
	site.tables["Task"].append(task("T10", status="Overdue"))


def test_a_job_waiting_for_review_leaves_the_open_list_and_joins_the_done_list_as_pending_review(site):
	add_waiting_jobs(site)

	open_jobs = [card for group in module.my_visits()["groups"] for card in group["visits"]]
	done = {card["name"]: card for card in module.done_visits()["visits"]}

	# T10 is Overdue with no Review Date: an ordinary late job, still to do.
	assert names(open_jobs) == ["T1", "T10"]
	assert (done["T7"]["status"], done["T9"]["status"]) == ("Pending Review", "Pending Review")
	assert (done["T7"]["customer_name"], done["T7"]["address"]) == (None, None)


def test_a_waiting_job_the_office_moved_to_working_by_hand_is_an_open_job_again(site):
	site.tables["Task"][0].update(status="Working", review_date="2026-11-05")

	open_jobs = [card for group in module.my_visits()["groups"] for card in group["visits"]]

	assert names(open_jobs) == ["T1"]
	assert "T1" not in names(module.done_visits()["visits"])


@pytest.mark.parametrize("job", ["T7", "T9"])
def test_a_job_waiting_for_review_is_locked_and_shows_what_was_sent_without_the_customer(site, job):
	add_waiting_jobs(site)

	visit = module.get_visit(job)

	assert (visit["status"], visit["is_done"], visit["can_finish"], visit["awaiting_review"]) == (
		"Pending Review",
		True,
		False,
		True,
	)
	assert (visit["details_hidden"], visit["customer_name"]) == (True, None)
	for call in (
		lambda: module.finish_visit(job, "Fully Completed", "Replaced the belt", hours=1),
		lambda: module.plan_visit(job, "2026-11-10"),
		lambda: module.upload_photo(job),
		lambda: module.delete_photo(job, "FILE-1"),
	):
		with pytest.raises(Invalid, match="waiting for the office to review"):
			call()


def test_a_job_sent_back_is_open_again_with_the_note_and_the_result_it_had(site):
	site.tables["Task"][0].update(
		status="Working",
		review_note="The belt photo is blurry.",
		work_done="Replaced the belt",
		completion_status="Fully Completed",
		signed_by="Jane Alvarez",
		customer_signature=PNG_SIGNATURE,
		contractor_hours=1.5,
	)

	visit = module.get_visit("T1")

	assert (visit["can_finish"], visit["is_done"], visit["awaiting_review"]) == (True, False, False)
	assert visit["review_note"] == "The belt photo is blurry."
	assert (visit["work_done"], visit["hours"], visit["signed_by"], visit["signed"]) == (
		"Replaced the belt",
		1.5,
		"Jane Alvarez",
		True,
	)


def test_a_job_sent_back_may_be_finished_again_without_the_customer_signing_again(site):
	doc = open_doc()
	doc.customer_signature = PNG_SIGNATURE

	with (
		mock.patch.object(module, "open_job", return_value=doc),
		mock.patch.object(module, "get_visit", return_value={"name": "T1"}),
	):
		module.finish_visit("T1", "Fully Completed", "Replaced the belt", hours=1, signed_by="Jane Alvarez")

	saved = doc.update.call_args.args[0]
	assert saved["status"] == "Pending Review"
	assert "customer_signature" not in saved


# Photos


def upload(site, content=JPEG, file_name="belt.jpg", photos_on_job=0):
	site.frappe.request.files.get.return_value = SimpleNamespace(
		filename=file_name, stream=mock.Mock(read=mock.Mock(return_value=content))
	)
	site.frappe.db.count.return_value = photos_on_job
	site.frappe.db.exists.return_value = True
	return module.upload_photo("T1")


def test_a_photo_is_added_to_the_job_as_a_private_file_of_the_kind_photo_by_the_person(site):
	upload(site)

	made = [call.args[0] for call in site.frappe.get_doc.call_args_list if isinstance(call.args[0], dict)]
	assert made == [
		{
			"doctype": "File",
			"file_name": "belt.jpg",
			"attached_to_doctype": "Task",
			"attached_to_name": "T1",
			"content": JPEG,
			"is_private": 1,
			"document_type": "Photo",
		}
	]
	site.made.save.assert_called_once_with(ignore_permissions=True)


def test_a_photo_that_is_not_a_picture_or_is_the_eleventh_is_refused(site):
	with pytest.raises(Invalid, match="JPEG, PNG or HEIC"):
		upload(site, content=b"%PDF-1.7", file_name="belt.jpg")
	with pytest.raises(Invalid, match="at most 10 photos"):
		upload(site, photos_on_job=10)


def test_a_photo_needs_the_posted_file(site):
	site.frappe.request.files.get.return_value = None

	with pytest.raises(Invalid, match="Choose a photo"):
		module.upload_photo("T1")


def test_a_photo_of_a_finished_job_is_refused(site):
	with pytest.raises(Invalid, match="already finished"):
		module.upload_photo("T2")


def test_the_photos_of_a_job_are_listed_by_name_and_the_callers_own_may_be_deleted(site):
	site.tables["File"] = [
		Row(
			name="FILE-1",
			file_name="a.jpg",
			owner="sam@acme.example",
			attached_to_doctype="Task",
			attached_to_name="T1",
			document_type="Photo",
		),
		Row(
			name="FILE-2",
			file_name="b.jpg",
			owner="dee@acme.example",
			attached_to_doctype="Task",
			attached_to_name="T1",
			document_type="Photo",
		),
		Row(
			name="FILE-3",
			file_name="c.pdf",
			owner="sam@acme.example",
			attached_to_doctype="Task",
			attached_to_name="T1",
			document_type="Manual",
		),
	]

	assert module.photos_of("T1") == [
		{"name": "FILE-1", "file_name": "a.jpg", "own": True},
		{"name": "FILE-2", "file_name": "b.jpg", "own": False},
	]


def test_a_person_deletes_a_photo_they_added_to_a_job_that_is_not_finished(site):
	site.tables["File"] = [
		Row(
			name="FILE-1",
			file_name="a.jpg",
			owner="sam@acme.example",
			attached_to_doctype="Task",
			attached_to_name="T1",
			document_type="Photo",
		),
	]

	module.delete_photo("T1", "FILE-1")

	site.frappe.delete_doc.assert_called_once_with("File", "FILE-1", ignore_permissions=True)


def test_a_person_may_not_delete_a_colleagues_photo_or_a_file_that_is_no_photo_of_the_job(site):
	site.tables["File"] = [
		Row(
			name="FILE-2",
			file_name="b.jpg",
			owner="dee@acme.example",
			attached_to_doctype="Task",
			attached_to_name="T1",
			document_type="Photo",
		),
		Row(
			name="FILE-4",
			file_name="d.jpg",
			owner="sam@acme.example",
			attached_to_doctype="Task",
			attached_to_name="T9",
			document_type="Photo",
		),
	]

	for file in ("FILE-2", "FILE-4", "FILE-NOT-THERE"):
		with pytest.raises(Denied):
			module.delete_photo("T1", file)

	site.frappe.delete_doc.assert_not_called()


def test_a_photo_of_a_finished_job_cannot_be_deleted(site):
	with pytest.raises(Invalid, match="already finished"):
		module.delete_photo("T2", "FILE-1")

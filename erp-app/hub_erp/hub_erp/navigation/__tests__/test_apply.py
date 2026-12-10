# License: MIT

import json
from pathlib import Path

from hub_erp.navigation import apply as module
from hub_erp.navigation.placements import (
	ACCOUNTS,
	INTEGRATIONS,
	PLACEMENTS,
	QUALITY,
	SETUP,
	STOCK,
	SYSTEM,
	Placement,
	Row,
)


def sidebar(*rows):
	"""A site layer as `get_site_sidebar_layer` returns it: each row is (type, link_type, link_to, child)."""
	return [
		{"type": kind, "link_type": link_type, "link_to": link_to, "child": child, "label": link_to}
		for kind, link_type, link_to, child in rows
	]


def names(arrangement):
	return [row["link_to"] for row in arrangement]


QUALITY_SIDEBAR = (
	("Link", "Workspace", "Quality", 0),
	("Section Break", None, None, 0),
	("Link", "Report", "Maintenance Schedules", 1),
	("Section Break", None, None, 0),
	("Link", "DocType", "Maintenance Schedule", 1),
	("Link", "DocType", "Maintenance Visit", 1),
	("Section Break", None, None, 0),
	("Link", "DocType", "Quality Inspection Template", 1),
)

INTEGRATIONS_SIDEBAR = (
	("Link", "DocType", "Connected App", 0),
	("Link", "DocType", "Push Notification", 0),
	("Link", "DocType", "Webhook", 0),
	("Link", "DocType", "Tax Service Settings", 0),
	("Link", "DocType", "Google Settings", 0),
	("Link", "DocType", "Social Login Key", 0),
)

SYSTEM_SIDEBAR = (
	("Link", "DocType", "System Settings", 0),
	("Section Break", None, None, 0),
	("Link", "DocType", "Scheduled Job Type", 1),
	("Link", "DocType", "Scheduled Job Log", 1),
	("Link", "DocType", "Background Task", 1),
	("Link", "DocType", "RQ Job", 1),
	("Section Break", None, None, 0),
	("Link", "DocType", "Error Log", 1),
)

WARRANTY_AND_RMA = (
	Placement(
		"DocType",
		"Maintenance Visit",
		True,
		(Row("DocType", "Warranty Claim", "Warranty Claim"), Row("DocType", "RMA", "RMA")),
	),
)


def test_the_rows_follow_the_row_they_name_inside_its_section():
	arrangement = sidebar(*QUALITY_SIDEBAR)

	added = module.insert_missing(arrangement, WARRANTY_AND_RMA)

	assert added == ["Warranty Claim", "RMA"]
	assert [row["link_to"] for row in arrangement[4:8]] == [
		"Maintenance Schedule",
		"Maintenance Visit",
		"Warranty Claim",
		"RMA",
	]
	assert [row["child"] for row in arrangement[6:8]] == [1, 1]
	assert all(row["added"] == 1 for row in arrangement[6:8])


def test_the_service_agent_finds_the_desk_and_the_case_screens_in_quality():
	arrangement = sidebar(*QUALITY_SIDEBAR)

	module.insert_missing(arrangement, PLACEMENTS[QUALITY])

	assert names(arrangement)[:2] == ["Quality", "Service Desk"]
	assert arrangement[1]["link_type"] == "Workspace"
	assert names(arrangement)[names(arrangement).index("Maintenance Visit") :][:4] == [
		"Maintenance Visit",
		"Issue",
		"Task",
		"Warranty Claim",
	]


def test_a_second_run_adds_nothing():
	arrangement = sidebar(*QUALITY_SIDEBAR)
	module.insert_missing(arrangement, WARRANTY_AND_RMA)
	before = list(arrangement)

	assert module.insert_missing(arrangement, WARRANTY_AND_RMA) == []
	assert arrangement == before


def test_a_row_the_site_hid_stays_hidden():
	arrangement = sidebar(*QUALITY_SIDEBAR)
	module.insert_missing(arrangement, WARRANTY_AND_RMA)
	next(row for row in arrangement if row["link_to"] == "RMA")["hidden"] = 1

	assert module.insert_missing(arrangement, WARRANTY_AND_RMA) == []
	assert next(row for row in arrangement if row["link_to"] == "RMA")["hidden"] == 1


def test_only_the_missing_rows_are_added():
	arrangement = sidebar(*QUALITY_SIDEBAR)
	arrangement.insert(6, {"type": "Link", "link_type": "DocType", "link_to": "RMA", "child": 1})

	added = module.insert_missing(arrangement, WARRANTY_AND_RMA)

	assert added == ["Warranty Claim"]
	assert names(arrangement).count("RMA") == 1


def test_the_rows_go_to_the_end_when_the_row_they_follow_is_gone():
	arrangement = sidebar(*QUALITY_SIDEBAR[:4])

	module.insert_missing(arrangement, WARRANTY_AND_RMA)

	assert names(arrangement)[-2:] == ["Warranty Claim", "RMA"]


def test_a_section_with_the_anchor_name_is_not_the_anchor():
	arrangement = [{"type": "Section Break", "link_type": "DocType", "link_to": "Maintenance Visit"}]

	assert module.position_after(arrangement, WARRANTY_AND_RMA[0]) == 1


def test_a_site_with_tax_service_gets_geolocation_tracking_and_ai_settings_right_after_it():
	arrangement = sidebar(*INTEGRATIONS_SIDEBAR)

	added = module.insert_missing(arrangement, PLACEMENTS[INTEGRATIONS])

	assert added == ["Geolocation", "Tracking", "AI"]
	assert names(arrangement)[:8] == [
		"Connected App",
		"Push Notification",
		"Webhook",
		"Tax Service Settings",
		"Geolocation Settings",
		"Tracking Settings",
		"AI Settings",
		"Google Settings",
	]


def test_traces_and_ai_agents_are_in_the_jobs_section_right_below_scheduled_job_log():
	arrangement = sidebar(*SYSTEM_SIDEBAR)

	added = module.insert_missing(arrangement, PLACEMENTS[SYSTEM])

	assert added == ["Traces", "AI Agents"]
	assert names(arrangement)[2:7] == [
		"Scheduled Job Type",
		"Scheduled Job Log",
		"traces",
		"AI Agent",
		"Background Task",
	]
	assert arrangement[4]["link_type"] == "Page"
	assert arrangement[4]["child"] == 1


NOT_IN_A_MENU = {"external-app", "exploded-view-viewer"}


def test_every_screen_of_the_module_has_a_place_in_an_erpnext_sidebar():
	screens = set()
	for path in (Path(__file__).parents[2] / "hub_erp").glob("*/*/*.json"):
		record = json.loads(path.read_text())
		if record["doctype"] in ("Page", "Report") or (
			record["doctype"] == "DocType" and not record.get("istable")
		):
			screens.add(record["name"])
	placed = {row.link_to for placements in PLACEMENTS.values() for p in placements for row in p.rows}

	assert set(PLACEMENTS) == {STOCK, QUALITY, SETUP, ACCOUNTS, INTEGRATIONS, SYSTEM}
	assert screens - NOT_IN_A_MENU <= placed


def added_row(link_type, link_to, label=None):
	return {"type": "Link", "link_type": link_type, "link_to": link_to, "label": label or link_to, "added": 1}


def site_has(*targets):
	return lambda link_type, link_to: (link_type, link_to) in targets


def test_an_added_row_whose_screen_the_site_no_longer_has_is_taken_out():
	arrangement = sidebar(*SYSTEM_SIDEBAR)
	arrangement.insert(4, added_row("DocType", "AI Job Settings", "AI Jobs"))

	dropped = module.drop_dead_rows(arrangement, site_has())

	assert dropped == ["AI Jobs"]
	assert "AI Job Settings" not in names(arrangement)
	assert len(arrangement) == len(SYSTEM_SIDEBAR)


def test_an_added_row_whose_screen_is_there_stays():
	arrangement = [added_row("DocType", "Warranty Claim"), added_row("Page", "traces")]

	assert (
		module.drop_dead_rows(arrangement, site_has(("DocType", "Warranty Claim"), ("Page", "traces"))) == []
	)
	assert names(arrangement) == ["Warranty Claim", "traces"]


def test_a_row_of_the_erps_own_layer_stays_even_when_its_screen_is_gone():
	arrangement = sidebar(("Link", "DocType", "Gone Settings", 0))

	assert module.drop_dead_rows(arrangement, site_has()) == []
	assert names(arrangement) == ["Gone Settings"]


def test_a_row_that_opens_an_address_and_a_section_stay():
	url_row = {"type": "Link", "link_type": "URL", "link_to": "https://example.com", "added": 1}
	section = {"type": "Section Break", "link_type": None, "link_to": None, "added": 1}
	arrangement = [url_row, section]

	assert module.drop_dead_rows(arrangement, site_has()) == []
	assert arrangement == [url_row, section]


def test_a_second_run_takes_out_nothing():
	arrangement = [added_row("DocType", "AI Job Settings"), added_row("DocType", "AI Agent")]
	exists = site_has(("DocType", "AI Agent"))
	module.drop_dead_rows(arrangement, exists)

	assert module.drop_dead_rows(arrangement, exists) == []
	assert names(arrangement) == ["AI Agent"]

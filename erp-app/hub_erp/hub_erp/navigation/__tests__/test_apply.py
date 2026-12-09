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


# The Quality sidebar of the ERP version 16 as it ships, down to the end of its Maintenance section.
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

# The framework's Integrations sidebar as the captain sees it on a site that has the Tax Service row.
INTEGRATIONS_SIDEBAR = (
	("Link", "DocType", "Connected App", 0),
	("Link", "DocType", "Push Notification", 0),
	("Link", "DocType", "Webhook", 0),
	("Link", "DocType", "Tax Service Settings", 0),
	("Link", "DocType", "Google Settings", 0),
	("Link", "DocType", "Social Login Key", 0),
)

# The framework's System sidebar of version 16 as it ships, down to its Logs section.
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


def test_a_site_with_tax_service_gets_geolocation_and_tracking_settings_right_after_it():
	arrangement = sidebar(*INTEGRATIONS_SIDEBAR)

	added = module.insert_missing(arrangement, PLACEMENTS[INTEGRATIONS])

	assert added == ["Geolocation", "Tracking"]
	assert names(arrangement)[:7] == [
		"Connected App",
		"Push Notification",
		"Webhook",
		"Tax Service Settings",
		"Geolocation Settings",
		"Tracking Settings",
		"Google Settings",
	]


def test_traces_ai_agents_and_ai_jobs_are_in_the_jobs_section_right_below_scheduled_job_log():
	arrangement = sidebar(*SYSTEM_SIDEBAR)

	added = module.insert_missing(arrangement, PLACEMENTS[SYSTEM])

	assert added == ["Traces", "AI Agents", "AI Jobs"]
	assert names(arrangement)[2:8] == [
		"Scheduled Job Type",
		"Scheduled Job Log",
		"traces",
		"AI Agent",
		"AI Job Settings",
		"Background Task",
	]
	assert arrangement[4]["link_type"] == "Page"
	assert arrangement[4]["child"] == 1


# The page `external-app` is opened from the app drawer's tiles, and `exploded-view-viewer` from an Exploded View, an Item
# and a BOM, not from a menu.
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

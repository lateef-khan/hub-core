# License: MIT
"""The tabs each fulfillment point makes. The rules come from the fulfillment model design
(data/hubcore-fulfillment-model-design, sections 3.5 and 4): one shared list layout of Sales Order per stage the
point shows, filtered on the point and the stage of the order's lines; a disabled point has none; a tab that staff
changed stays as they left it. The six names of the "Ship queue" point are the six tabs every site has today."""

import json
from unittest import mock

import pytest

from hub_erp.shipping import layouts as module


class Row(dict):
	__getattr__ = dict.get


def tab_row(stage, tab_name, show=1):
	return Row(stage=stage, tab_name=tab_name, show=show)


@pytest.fixture
def site():
	"""The List Filters for everyone on Sales Order, by name, as the framework stores them."""
	state = {"layouts": {}, "made": [], "deleted": [], "changed": {}, "points": [], "row_names": {}}
	counter = iter(range(1, 1000))

	def get_all(doctype, **kwargs):
		if doctype == "Fulfillment Point":
			return list(state["points"])

		return [Row(name=name, **layout) for name, layout in state["layouts"].items()]

	def get_doc(values):
		doc = mock.Mock()

		def insert(**kwargs):
			name = f"LF-{next(counter)}"
			state["layouts"][name] = dict(values)
			state["made"].append(values["filter_name"])

		doc.insert.side_effect = insert
		return doc

	def set_value(doctype, name, values, **kwargs):
		if doctype == "Fulfillment Point Tab":
			state["row_names"][name] = values["tab_name"]
			return

		state["layouts"][name].update(values)
		state["changed"][name] = values

	def delete_doc(doctype, name, **kwargs):
		state["deleted"].append(state["layouts"].pop(name)["filter_name"])

	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.side_effect = get_all
		frappe.get_doc.side_effect = get_doc
		frappe.db.set_value.side_effect = set_value
		frappe.delete_doc.side_effect = delete_doc
		yield state


def ship_rows(point="Ship queue"):
	return module.tab_rows(point, "Ship", [])


def tabs_by_name(state):
	return {layout["filter_name"]: layout for layout in state["layouts"].values()}


def test_a_ship_point_called_ship_queue_has_todays_six_tab_names_in_todays_menu_order():
	assert [row["tab_name"] for row in ship_rows()] == [
		"Ship queue: Awaiting payment",
		"Ship queue: Back ordered",
		"Ship queue: On hold",
		"Ship queue: Picking",
		"Ship queue: Ready",
		"Ship queue: Shipped (7 days)",
	]


def test_a_partner_point_has_with_partner_in_place_of_ready_and_picking():
	assert [row["tab_name"] for row in module.tab_rows("Partner ships", "Partner", [])] == [
		"Partner ships: Awaiting payment",
		"Partner ships: Back ordered",
		"Partner ships: On hold",
		"Partner ships: With partner",
		"Partner ships: Shipped (7 days)",
	]


def test_a_pickup_point_has_ready_for_pickup_and_collected_tabs_in_the_designs_order():
	assert [row["tab_name"] for row in module.tab_rows("Counter", "Pickup", [])] == [
		"Counter: Awaiting payment",
		"Counter: Back ordered",
		"Counter: Ready",
		"Counter: Picking",
		"Counter: Ready for pickup",
		"Counter: On hold",
		"Counter: Collected (7 days)",
	]


def test_the_collected_tab_shows_the_last_7_days_newest_first(site):
	module.sync_tabs("Counter", module.tab_rows("Counter", "Pickup", []), enabled=True)
	collected = tabs_by_name(site)["Counter: Collected (7 days)"]
	assert json.loads(collected["filters"]) == [
		["Sales Order Item", "fulfillment_point", "=", "Counter"],
		["Sales Order Item", "fulfillment_stage", "=", "Collected"],
		["Sales Order Item", "fulfillment_shipped_on", "Timespan", "last 7 days"],
	]
	assert (collected["sort_field"], collected["sort_order"]) == ("last_shipped_on", "desc")


def test_a_point_keeps_its_own_tab_names_order_and_hidden_stages_and_gets_the_missing_stages():
	rows = [
		tab_row("Ready", "To pick"),
		tab_row("Back ordered", "Waiting", show=0),
		tab_row("Ready", "Twice"),
	]
	assert [
		(row["stage"], row["tab_name"], row["show"]) for row in module.tab_rows("Dock", "Ship", rows)
	] == [
		("Ready", "To pick", 1),
		("Back ordered", "Waiting", 0),
		("Awaiting payment", "Dock: Awaiting payment", 1),
		("On hold", "Dock: On hold", 1),
		("Picking", "Dock: Picking", 1),
		("Shipped", "Dock: Shipped (7 days)", 1),
	]


def test_a_stage_the_type_does_not_have_is_dropped():
	rows = module.tab_rows("Partner ships", "Partner", [tab_row("Ready", "Ready to go")])
	assert "Ready" not in [row["stage"] for row in rows]


def test_a_point_makes_one_tab_per_stage_it_shows_filtered_on_its_lines(site):
	module.sync_tabs("Partner ships", module.tab_rows("Partner ships", "Partner", []), enabled=True)
	tabs = tabs_by_name(site)
	with_partner = tabs["Partner ships: With partner"]
	assert json.loads(with_partner["filters"]) == [
		["Sales Order Item", "fulfillment_point", "=", "Partner ships"],
		["Sales Order Item", "fulfillment_stage", "=", "With partner"],
	]
	assert (with_partner["sort_field"], with_partner["sort_order"]) == ("ship_queue_order", "asc")
	assert with_partner["reference_doctype"] == "Sales Order"


def test_the_shipped_tab_shows_the_last_7_days_newest_first(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	shipped = tabs_by_name(site)["Ship queue: Shipped (7 days)"]
	assert json.loads(shipped["filters"]) == [
		["Sales Order Item", "fulfillment_point", "=", "Ship queue"],
		["Sales Order Item", "fulfillment_stage", "=", "Shipped"],
		["Sales Order Item", "fulfillment_shipped_on", "Timespan", "last 7 days"],
	]
	assert (shipped["sort_field"], shipped["sort_order"]) == ("last_shipped_on", "desc")


def test_the_tabs_come_in_the_points_order(site):
	rows = [tab_row("Ready", "To pick"), tab_row("Back ordered", "Waiting")]
	module.sync_tabs("Dock", module.tab_rows("Dock", "Ship", rows), enabled=True)
	tabs = sorted(tabs_by_name(site).values(), key=lambda layout: layout["layout_order"])
	assert [layout["filter_name"] for layout in tabs][:2] == ["To pick", "Waiting"]


def test_a_stage_the_point_hides_has_no_tab_and_its_old_tab_goes(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	rows = [
		tab_row(row["stage"], row["tab_name"], 0 if row["stage"] == "On hold" else 1) for row in ship_rows()
	]
	module.sync_tabs("Ship queue", rows, enabled=True)
	assert site["deleted"] == ["Ship queue: On hold"]
	assert "Ship queue: On hold" not in tabs_by_name(site)


def test_a_new_tab_name_renames_the_points_tab(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	rows = [
		tab_row(row["stage"], "To pick" if row["stage"] == "Ready" else row["tab_name"])
		for row in ship_rows()
	]
	module.sync_tabs("Ship queue", rows, enabled=True)
	assert "To pick" in tabs_by_name(site)
	assert "Ship queue: Ready" not in tabs_by_name(site)
	assert site["made"].count("To pick") == 0


def test_saving_a_point_again_with_no_change_writes_nothing(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	assert len(site["made"]) == 6
	assert site["changed"] == {}


def test_a_disabled_point_has_no_tabs_and_other_points_keep_theirs(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	module.sync_tabs("Partner ships", module.tab_rows("Partner ships", "Partner", []), enabled=True)
	module.sync_tabs("Partner ships", module.tab_rows("Partner ships", "Partner", []), enabled=False)
	assert sorted(tabs_by_name(site)) == sorted(row["tab_name"] for row in ship_rows())


def test_a_tab_staff_changed_stays_as_they_left_it(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	ready = next(
		name for name, layout in site["layouts"].items() if layout["filter_name"] == "Ship queue: Ready"
	)
	changed = [
		["Sales Order Item", "fulfillment_point", "=", "Ship queue"],
		["Sales Order Item", "fulfillment_stage", "=", "Ready"],
		["Sales Order", "customer", "=", "CUST-1"],
	]
	site["layouts"][ready]["filters"] = json.dumps(changed)
	module.sync_tabs("Ship queue", ship_rows(), enabled=False)
	assert tabs_by_name(site) == {"Ship queue: Ready": site["layouts"][ready]}


def test_saving_the_point_again_makes_no_second_tab_beside_one_staff_changed(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	ready = next(
		name for name, layout in site["layouts"].items() if layout["filter_name"] == "Ship queue: Ready"
	)
	site["layouts"][ready]["filters"] = json.dumps([["Sales Order", "customer", "=", "CUST-1"]])
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	names = [layout["filter_name"] for layout in site["layouts"].values()]
	assert names.count("Ship queue: Ready") == 1
	assert len(names) == 6


def test_a_tab_saved_again_in_desk_with_the_same_filters_is_still_the_points(site):
	# Desk saves each filter with a fifth value (hidden).
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	for layout in site["layouts"].values():
		layout["filters"] = json.dumps([[*rule, False] for rule in json.loads(layout["filters"])])
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	assert len(site["made"]) == 6


def numbered_rows(rows):
	"""The point's Tabs table as saved: each row has its own name."""
	return [Row(name=f"row-{number}", **row) for number, row in enumerate(rows, 1)]


def test_a_renamed_point_renames_its_tabs_and_keeps_filtering_on_its_lines(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	made = len(site["made"])
	module.rename_tabs("Ship queue", "Spirit queue", numbered_rows(ship_rows("Ship queue")), enabled=True)
	tabs = tabs_by_name(site)
	assert sorted(tabs) == [
		"Spirit queue: Awaiting payment",
		"Spirit queue: Back ordered",
		"Spirit queue: On hold",
		"Spirit queue: Picking",
		"Spirit queue: Ready",
		"Spirit queue: Shipped (7 days)",
	]
	assert json.loads(tabs["Spirit queue: Ready"]["filters"]) == [
		["Sales Order Item", "fulfillment_point", "=", "Spirit queue"],
		["Sales Order Item", "fulfillment_stage", "=", "Ready"],
	]
	assert len(site["made"]) == made
	assert site["deleted"] == []


def test_a_renamed_point_renames_the_rows_of_its_tabs_table_that_start_with_its_name(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	rows = numbered_rows([tab_row("Ready", "To pick"), tab_row("Back ordered", "Ship queue: Back ordered")])
	module.rename_tabs("Ship queue", "Spirit queue", rows, enabled=True)
	assert site["row_names"] == {"row-2": "Spirit queue: Back ordered"}


def test_a_renamed_point_keeps_a_tab_name_staff_chose(site):
	rows = [tab_row("Ready", "To pick")]
	module.sync_tabs("Ship queue", module.tab_rows("Ship queue", "Ship", rows), enabled=True)
	module.rename_tabs(
		"Ship queue", "Spirit queue", numbered_rows(module.tab_rows("Ship queue", "Ship", rows)), enabled=True
	)
	assert "To pick" in tabs_by_name(site)
	assert json.loads(tabs_by_name(site)["To pick"]["filters"])[0] == [
		"Sales Order Item",
		"fulfillment_point",
		"=",
		"Spirit queue",
	]


def test_a_renamed_point_leaves_another_points_tabs_alone(site):
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	module.sync_tabs("Counter", module.tab_rows("Counter", "Pickup", []), enabled=True)
	module.rename_tabs("Ship queue", "Spirit queue", numbered_rows(ship_rows()), enabled=True)
	assert "Counter: Ready" in tabs_by_name(site)
	assert json.loads(tabs_by_name(site)["Counter: Ready"]["filters"])[0][3] == "Counter"


def test_the_layout_menu_groups_each_points_own_tabs_in_menu_order_with_the_stage_as_label(site):
	site["points"] = ["Ship queue", "Counter"]
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	module.sync_tabs("Counter", module.tab_rows("Counter", "Pickup", []), enabled=True)
	groups = module.point_tab_groups()
	assert [group["label"] for group in groups] == ["Ship queue", "Counter"]
	assert groups[0]["layouts"] == [
		{"name": "Ship queue: Awaiting payment", "label": "Awaiting payment"},
		{"name": "Ship queue: Back ordered", "label": "Back ordered"},
		{"name": "Ship queue: On hold", "label": "On hold"},
		{"name": "Ship queue: Picking", "label": "Picking"},
		{"name": "Ship queue: Ready", "label": "Ready"},
		{"name": "Ship queue: Shipped (7 days)", "label": "Shipped (7 days)"},
	]
	assert groups[1]["layouts"][-1] == {"name": "Counter: Collected (7 days)", "label": "Collected (7 days)"}


def test_a_tab_with_a_name_staff_chose_is_labelled_with_that_name(site):
	site["points"] = ["Ship queue"]
	rows = [tab_row("Ready", "To pick")]
	module.sync_tabs("Ship queue", module.tab_rows("Ship queue", "Ship", rows), enabled=True)
	tabs = module.point_tab_groups()[0]["layouts"]
	assert tabs[0] == {"name": "To pick", "label": "To pick"}


def test_the_layout_menu_leaves_out_other_layouts_and_tabs_staff_changed(site):
	site["points"] = ["Ship queue"]
	module.sync_tabs("Ship queue", ship_rows(), enabled=True)
	site["layouts"]["LF-drafts"] = {
		"filter_name": "Drafts",
		"filters": json.dumps([["Sales Order", "docstatus", "=", 0]]),
		"layout_order": 0,
	}
	ready = next(
		name for name, layout in site["layouts"].items() if layout["filter_name"] == "Ship queue: Ready"
	)
	site["layouts"][ready]["filters"] = json.dumps([["Sales Order", "customer", "=", "CUST-1"]])
	names = [tab["name"] for tab in module.point_tab_groups()[0]["layouts"]]
	assert "Drafts" not in names
	assert "Ship queue: Ready" not in names
	assert len(names) == 5


def test_a_point_with_no_tabs_has_no_group(site):
	site["points"] = ["Ship queue"]
	assert module.point_tab_groups() == []

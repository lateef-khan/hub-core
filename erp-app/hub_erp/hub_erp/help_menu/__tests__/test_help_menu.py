# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.help_menu import help_menu

# The six rows the framework version 16 and the ERP version 16 put in Navbar Settings' Help items, plus a local one.
ABOUT = ("About", "Action", None, "frappe.ui.toolbar.show_about()")
SYSTEM_HEALTH = ("System Health", "Route", "/desk/system-health-report", None)
FRAPPE_SUPPORT = ("Frappe Support", "Route", "https://frappe.io/support", None)
DOCUMENTATION = ("Documentation", "Route", "https://docs.erpnext.com/", None)
USER_FORUM = ("User Forum", "Route", "https://discuss.frappe.io", None)
FRAPPE_SCHOOL = ("Frappe School", "Route", "https://frappe.io/school?utm_source=in_app", None)
REPORT_AN_ISSUE = ("Report an Issue", "Route", "https://github.com/frappe/erpnext/issues", None)
SHIPPED_ROWS = (
	ABOUT,
	SYSTEM_HEALTH,
	FRAPPE_SUPPORT,
	DOCUMENTATION,
	USER_FORUM,
	FRAPPE_SCHOOL,
	REPORT_AN_ISSUE,
)


def _row(label, item_type, route, action, hidden=0):
	return SimpleNamespace(item_label=label, item_type=item_type, route=route, action=action, hidden=hidden)


@pytest.mark.parametrize(
	"row", [ABOUT, FRAPPE_SUPPORT, DOCUMENTATION, USER_FORUM, FRAPPE_SCHOOL, REPORT_AN_ISSUE]
)
def test_a_row_for_the_about_dialog_or_a_frappe_page_is_a_frappe_item(row):
	assert help_menu.is_frappe_help_item(_row(*row))


@pytest.mark.parametrize(
	"route",
	[
		"/desk/system-health-report",
		"https://wiki.acme.example/help",
		"https://github.com/acme/handbook",
		"https://notfrappe.io.example.com/",
		"https://evilfrappe.io/",
	],
)
def test_a_local_route_and_another_site_are_not_frappe_items(route):
	assert not help_menu.is_frappe_help_item(_row("Help", "Route", route, None))


def test_an_action_other_than_about_is_not_a_frappe_item():
	assert not help_menu.is_frappe_help_item(
		_row("Shortcuts", "Action", None, "frappe.ui.toolbar.show_shortcuts(event)")
	)


def test_every_shipped_row_but_system_health_is_hidden_and_the_settings_are_saved():
	settings = mock.Mock(help_dropdown=[_row(*row) for row in SHIPPED_ROWS])
	with mock.patch.object(help_menu, "frappe") as frappe:
		frappe.get_single.return_value = settings

		hidden = help_menu.hide_frappe_help_items()

	frappe.get_single.assert_called_once_with("Navbar Settings")
	assert hidden == [
		"About",
		"Frappe Support",
		"Documentation",
		"User Forum",
		"Frappe School",
		"Report an Issue",
	]
	assert {row.item_label: row.hidden for row in settings.help_dropdown} == {
		"About": 1,
		"System Health": 0,
		"Frappe Support": 1,
		"Documentation": 1,
		"User Forum": 1,
		"Frappe School": 1,
		"Report an Issue": 1,
	}
	settings.save.assert_called_once_with()


def test_a_second_run_hides_nothing_and_saves_nothing():
	settings = mock.Mock(
		help_dropdown=[_row(*row, hidden=1) for row in SHIPPED_ROWS if row is not SYSTEM_HEALTH]
	)
	settings.help_dropdown.append(_row(*SYSTEM_HEALTH))
	with mock.patch.object(help_menu, "frappe") as frappe:
		frappe.get_single.return_value = settings

		assert help_menu.hide_frappe_help_items() == []

	settings.save.assert_not_called()

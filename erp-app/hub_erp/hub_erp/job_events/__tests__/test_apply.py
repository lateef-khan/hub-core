# License: MIT

from unittest import mock

from hub_erp.job_events import apply


def test_the_monitor_is_turned_on_in_the_sites_config():
	with (
		mock.patch.object(apply, "frappe") as frappe,
		mock.patch.object(apply, "update_site_config") as update_site_config,
	):
		frappe.conf = {}
		apply.apply_monitor()

	update_site_config.assert_called_once_with("monitor", 1)


def test_a_site_with_the_monitor_on_is_not_written_again():
	with (
		mock.patch.object(apply, "frappe") as frappe,
		mock.patch.object(apply, "update_site_config") as update_site_config,
	):
		frappe.conf = {"monitor": 1}
		apply.apply_monitor()

	update_site_config.assert_not_called()

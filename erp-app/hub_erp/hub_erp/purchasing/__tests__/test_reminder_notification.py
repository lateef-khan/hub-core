# License: MIT

from unittest import mock

import pytest

from hub_erp.purchasing import reminder_notification as module


class Site:
	"""The records of a site: its Notifications, its roles and its site defaults."""

	def __init__(self, roles=("Purchase User",)):
		self.roles = set(roles)
		self.notifications = {}
		self.defaults = {}

	def exists(self, doctype, name):
		return name in (self.roles if doctype == "Role" else self.notifications)

	def get_doc(self, values):
		site = self

		class Doc:
			def insert(self):
				site.notifications[values["name"]] = values

		return Doc()


@pytest.fixture
def site():
	site = Site()
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.side_effect = site.exists
		frappe.get_doc.side_effect = site.get_doc
		frappe.db.get_default.side_effect = site.defaults.get
		frappe.db.set_default.side_effect = site.defaults.__setitem__
		frappe.flags.in_install = False
		site.flags = frappe.flags
		yield site


def test_the_first_run_makes_the_notification(site):
	assert module.apply_reminder_notification() == ["Draft Purchase Orders Ready"]
	notification = site.notifications["Draft Purchase Orders Ready"]
	assert notification["document_type"] == "Supplier Group"
	assert (notification["event"], notification["value_changed"]) == ("Value Change", "last_order_date")
	assert notification["send_system_notification"] == 1
	assert notification["recipients"] == [{"receiver_by_role": "Purchase User"}]
	assert "is_standard" not in notification


def test_a_notification_a_user_deleted_is_not_made_again(site):
	module.apply_reminder_notification()
	del site.notifications["Draft Purchase Orders Ready"]
	assert module.apply_reminder_notification() == []
	assert site.notifications == {}


def test_a_notification_a_user_edited_is_not_changed(site):
	module.apply_reminder_notification()
	site.notifications["Draft Purchase Orders Ready"] = {"name": "Draft Purchase Orders Ready", "enabled": 0}
	assert module.apply_reminder_notification() == []
	assert site.notifications["Draft Purchase Orders Ready"] == {
		"name": "Draft Purchase Orders Ready",
		"enabled": 0,
	}


def test_a_notification_of_that_name_that_is_there_is_kept_as_it_is(site):
	site.notifications["Draft Purchase Orders Ready"] = {"enabled": 0}
	assert module.apply_reminder_notification() == []
	assert site.notifications["Draft Purchase Orders Ready"] == {"enabled": 0}
	assert module.apply_reminder_notification() == []


def test_a_site_without_the_buyers_role_waits_for_the_next_run(site):
	site.roles.clear()
	assert module.apply_reminder_notification() == []
	assert site.notifications == {}
	site.roles.add("Purchase User")
	assert module.apply_reminder_notification() == ["Draft Purchase Orders Ready"]


def test_nothing_is_made_while_hub_erp_installs_and_the_next_run_makes_it(site):
	site.flags.in_install = "hub_erp"

	assert module.apply_reminder_notification() == []
	assert site.notifications == {}

	site.flags.in_install = False

	assert module.apply_reminder_notification() == ["Draft Purchase Orders Ready"]

# License: MIT
"""The two Notifications on a contractor's Assignment Offer. Their texts are Jinja that the framework renders and their conditions are Python that
the framework evaluates; here both run against a small fake of `frappe`, so a slip in either shows without a site."""

from types import SimpleNamespace
from unittest import mock

import jinja2
import pytest

from hub_erp.service.contractors import offer_notification as module

SITE_URL = "https://erp.example.com"


@pytest.fixture
def site():
	"""A site where no Notification is made yet. `site.notifications` is what `insert` was called with."""
	notifications = []
	existing = set()
	defaults = set()

	def get_doc(values):
		return SimpleNamespace(insert=lambda: notifications.append(values))

	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_doc.side_effect = get_doc
		frappe.db.exists.side_effect = lambda doctype, name: name in existing
		frappe.db.get_default.side_effect = lambda key: key in defaults
		frappe.db.set_default.side_effect = lambda key, value: defaults.add(key)
		yield SimpleNamespace(notifications=notifications, existing=existing, defaults=defaults)


def test_both_notifications_are_made_the_first_time_and_both_start_turned_off(site):
	assert module.apply_offer_notifications() == ["New contractor offer", "Contractor job accepted"]

	offer, job = site.notifications
	assert (offer["name"], offer["enabled"], offer["event"]) == ("New contractor offer", 0, "New")
	assert (job["name"], job["enabled"], job["event"], job["value_changed"]) == (
		"Contractor job accepted",
		0,
		"Value Change",
		"status",
	)
	for values in site.notifications:
		assert values["document_type"] == "Assignment Offer"
	assert offer["recipients"] == [{"receiver_by_document_field": "party_email"}]
	assert job["recipients"] == [{"receiver_by_document_field": "party_email"}]


def test_a_second_run_makes_nothing_and_a_notification_a_company_deleted_is_not_made_again(site):
	module.apply_offer_notifications()
	site.notifications.clear()

	assert module.apply_offer_notifications() == []
	assert site.notifications == []


def test_a_notification_a_company_already_made_by_that_name_is_left_alone_and_the_other_is_made(site):
	site.existing.add("New contractor offer")

	assert module.apply_offer_notifications() == ["Contractor job accepted"]


# What they say


def fake_frappe():
	"""The `frappe` the Jinja and the condition see. The visit (a Task) is TASK-1, "Fix belt"."""
	return SimpleNamespace(
		db=SimpleNamespace(get_value=lambda doctype, name, field: "Fix belt"),
		utils=SimpleNamespace(
			get_url=lambda path: SITE_URL + path, format_datetime=lambda value: "Nov 5, 9:00 AM"
		),
	)


def offer(status):
	return SimpleNamespace(
		party_type="Supplier", status=status, reference_name="TASK-1", reply_by="2026-11-05 09:00:00"
	)


def render(text):
	return jinja2.Environment().from_string(text).render(frappe=fake_frappe(), doc=offer("Accepted"))


def test_the_job_email_names_the_job_from_the_visits_fields():
	assert render(module.ACCEPTED_SUBJECT) == "Job: TASK-1"
	assert render(module.ACCEPTED_MESSAGE) == "<p>You have a new job: Fix belt.</p>"


@pytest.mark.parametrize(("status", "sent"), [("Accepted", True), ("Offered", False), ("Declined", False)])
def test_the_job_email_is_sent_for_an_accept_with_the_frappe_a_notification_condition_gets(status, sent):
	# The framework evaluates a Notification's condition with a `frappe` that has only `utils`.
	frappe = SimpleNamespace(utils=fake_frappe().utils)

	assert bool(eval(module.ACCEPTED_CONDITION, {"doc": offer(status), "frappe": frappe})) is sent


def test_the_offer_email_has_the_signed_links_and_a_link_to_the_offers_in_field_service():
	frappe = fake_frappe()
	links = SimpleNamespace(accept_url=f"{SITE_URL}/accept", decline_url=f"{SITE_URL}/decline")

	message = (
		jinja2.Environment()
		.from_string(module.OFFER_MESSAGE)
		.render(frappe=frappe, doc=offer("Offered"), contractor_offer_links=lambda doc: links)
	)

	assert f'<a href="{SITE_URL}/accept">Accept the job</a>' in message
	assert f'<a href="{SITE_URL}/decline">Decline the job</a>' in message
	assert f'<a href="{SITE_URL}/field-service?tab=offers">Open in Field Service</a>' in message


# The framework's Data field holds 140 characters unless a DocType says more (the Notification `subject`
# field says nothing more), and a migrate refuses a longer value. An install does not check it, so only a test can.
DATA_FIELD_LENGTH = 140


def test_each_notification_is_made_with_a_subject_that_fits_a_data_field(site):
	module.apply_offer_notifications()

	for values in site.notifications:
		assert len(values["subject"]) <= DATA_FIELD_LENGTH

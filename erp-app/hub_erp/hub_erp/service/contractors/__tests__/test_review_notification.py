# License: MIT
"""The three Notifications on a Task that a contractor finished. Their texts are Jinja that the framework renders and their conditions are
Python that the framework evaluates; here both run against a small fake of `frappe`, so a slip in either shows without a site."""

from types import SimpleNamespace
from unittest import mock

import jinja2
import pytest

from hub_erp.service.contractors import offer_notification
from hub_erp.service.contractors import review_notification as module

SITE_URL = "https://erp.example.com"
NAMES = ["Contractor result to review", "Result sent back", "Result approved"]


@pytest.fixture
def site():
	"""A site where no Notification is made yet. `site.notifications` is what `insert` was called with, by name."""
	notifications = {}
	existing = set()
	defaults = set()

	def get_doc(values):
		return SimpleNamespace(insert=lambda: notifications.update({values["name"]: values}))

	with mock.patch.object(offer_notification, "frappe") as frappe:
		frappe.get_doc.side_effect = get_doc
		frappe.db.exists.side_effect = lambda doctype, name: name in existing
		frappe.db.get_default.side_effect = lambda key: key in defaults
		frappe.db.set_default.side_effect = lambda key, value: defaults.add(key)
		yield SimpleNamespace(notifications=notifications, existing=existing, defaults=defaults)


def test_the_three_notifications_are_made_the_first_time_with_the_result_waiting_off_until_a_company_sets_its_inbox(
	site,
):
	assert module.apply_review_notifications() == NAMES

	waiting, sent_back, approved = (site.notifications[name] for name in NAMES)
	assert (waiting["enabled"], sent_back["enabled"], approved["enabled"]) == (0, 1, 0)
	for values in site.notifications.values():
		assert (values["document_type"], values["event"], values["value_changed"]) == (
			"Task",
			"Value Change",
			"status",
		)
	# Hub Core names no company: the shared inbox is the Notification's own CC, which the company fills in.
	assert (waiting["channel"], waiting["recipients"]) == ("Email", [{"cc": ""}])
	for values in (sent_back, approved):
		assert (values["channel"], values["recipients"]) == (
			"Email",
			[{"receiver_by_document_field": "contractor_email"}],
		)


def test_a_second_run_makes_nothing_and_a_notification_a_company_deleted_is_not_made_again(site):
	module.apply_review_notifications()
	site.notifications.clear()

	assert module.apply_review_notifications() == []
	assert site.notifications == {}


def test_a_notification_a_company_already_made_by_that_name_is_left_alone_and_the_others_are_made(site):
	site.existing.add("Result approved")

	assert module.apply_review_notifications() == NAMES[:2]


# What they say


def fake_frappe():
	return SimpleNamespace(utils=SimpleNamespace(get_url=lambda path: SITE_URL + path))


def task(status, **values):
	defaults = {
		"name": "TASK-1",
		"subject": "Fix belt",
		"contractor": "Acme Repair",
		"review_note": None,
	}
	return SimpleNamespace(status=status, **{**defaults, **values})


def sent(name, doc):
	"""Whether the framework sends the Notification for `doc`, with the `frappe` a Notification's condition gets."""
	condition = module.NOTIFICATIONS[name]["condition"]

	return bool(eval(condition, {"doc": doc, "frappe": fake_frappe()}))


def render(name, field, doc):
	text = module.NOTIFICATIONS[name][field]

	return jinja2.Environment().from_string(text).render(frappe=fake_frappe(), doc=doc)


@pytest.mark.parametrize(
	("status", "contractor", "is_sent"),
	[
		("Pending Review", "Acme Repair", True),
		# A project Task can wait for review too; it is not a contractor's job.
		("Pending Review", None, False),
		("Working", "Acme Repair", False),
		("Completed", "Acme Repair", False),
	],
)
def test_the_office_inbox_is_told_when_a_contractor_job_waits_for_review(status, contractor, is_sent):
	assert sent("Contractor result to review", task(status, contractor=contractor)) is is_sent


@pytest.mark.parametrize(
	("status", "note", "is_sent"),
	[
		("Working", "The belt photo is blurry.", True),
		# A job that goes to Working another way has no note to send.
		("Working", None, False),
		("Pending Review", "The belt photo is blurry.", False),
	],
)
def test_the_contractor_is_told_only_when_a_job_is_sent_back_with_a_note(status, note, is_sent):
	assert sent("Result sent back", task(status, review_note=note)) is is_sent


@pytest.mark.parametrize(
	("status", "contractor", "is_sent"),
	[("Completed", "Acme Repair", True), ("Completed", None, False), ("Working", "Acme Repair", False)],
)
def test_the_contractor_is_told_of_an_approval_only_for_a_completed_contractor_job(
	status, contractor, is_sent
):
	assert sent("Result approved", task(status, contractor=contractor)) is is_sent


def test_the_sent_back_email_carries_the_office_note_and_a_link_to_field_service():
	doc = task("Working", review_note="The belt photo is blurry.")

	assert render("Result sent back", "subject", doc) == "Result sent back: TASK-1"
	message = render("Result sent back", "message", doc)
	assert "The belt photo is blurry." in message
	assert "Fix belt" in message
	assert f'<a href="{SITE_URL}/field-service">Open in Field Service</a>' in message


def test_the_office_note_is_shown_as_text_not_as_markup():
	message = render("Result sent back", "message", task("Working", review_note="<b>Retake</b> the photo"))

	assert "&lt;b&gt;Retake&lt;/b&gt; the photo" in message


def test_the_waiting_and_approved_texts_name_the_job():
	doc = task("Pending Review")

	assert render("Contractor result to review", "subject", doc) == "Result to review: TASK-1"
	assert "Acme Repair" in render("Contractor result to review", "message", doc)
	assert "Fix belt" in render("Result approved", "message", doc)


# The framework's Data field holds 140 characters unless a DocType says more (the Notification `subject` field says nothing more),
# and a migrate refuses a longer value. An install does not check it, so only a test can.
DATA_FIELD_LENGTH = 140


def test_each_notification_is_made_with_a_subject_that_fits_a_data_field(site):
	module.apply_review_notifications()

	for values in site.notifications.values():
		assert len(values["subject"]) <= DATA_FIELD_LENGTH

# License: MIT
"""The two Notifications on a Contractor Offer. Their texts are Jinja that Frappe renders and their conditions are Python that
Frappe evaluates; here both run against a small fake of `frappe`, so a slip in either shows without a site."""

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


def test_both_notifications_are_made_the_first_time_and_the_job_email_is_on_and_the_offer_email_is_off(site):
	assert module.apply_offer_notifications() == ["New contractor offer", "Contractor job accepted"]

	offer, job = site.notifications
	assert (offer["name"], offer["enabled"], offer["event"]) == ("New contractor offer", 0, "New")
	assert (job["name"], job["enabled"], job["event"], job["value_changed"]) == (
		"Contractor job accepted",
		1,
		"Value Change",
		"status",
	)
	for values in site.notifications:
		assert values["document_type"] == "Contractor Offer"
	assert offer["recipients"] == [{"receiver_by_document_field": "contractor_email"}]
	assert [recipient["receiver_by_document_field"] for recipient in job["recipients"]] == [
		"contractor_email"
	]


def test_a_second_run_makes_nothing_and_a_notification_a_company_deleted_is_not_made_again(site):
	module.apply_offer_notifications()
	site.notifications.clear()

	assert module.apply_offer_notifications() == []
	assert site.notifications == []


def test_a_notification_a_company_already_made_by_that_name_is_left_alone_and_the_other_is_made(site):
	site.existing.add("New contractor offer")

	assert module.apply_offer_notifications() == ["Contractor job accepted"]


# What they say


def fake_frappe(template_name="CT Contractor Job"):
	"""The `frappe` the Jinja and the condition see. The Email Template is the one of the live test: its subject is
	"Visit {{ name }}" and its text "Please take visit {{ name }}.", rendered with the Task's fields."""
	task = {"name": "TASK-1", "subject": "Fix belt"}
	environment = jinja2.Environment()

	class EmailTemplate:
		def get_formatted_email(self, values):
			return {
				"subject": environment.from_string("Visit {{ name }}").render(values),
				"message": environment.from_string("Please take visit {{ name }}.").render(values),
			}

	def get_doc(doctype, name):
		assert (doctype, name) in (("Task", "TASK-1"), ("Email Template", template_name))
		return SimpleNamespace(as_dict=lambda: task) if doctype == "Task" else EmailTemplate()

	return SimpleNamespace(
		get_doc=get_doc,
		db=SimpleNamespace(
			get_single_value=lambda doctype, field: template_name,
			get_value=lambda doctype, name, field: "Fix belt",
		),
		utils=SimpleNamespace(
			get_url=lambda path: SITE_URL + path, format_datetime=lambda value: "Nov 5, 9:00 AM"
		),
	)


def offer(status):
	return SimpleNamespace(status=status, reference_name="TASK-1", reply_by="2026-11-05 09:00:00")


def job_email(part, template_name="CT Contractor Job"):
	"""What Frappe renders for the subject or the message: the Jinja text, with `contractor_job_email` as the hook gives it."""
	frappe = fake_frappe(template_name)

	def call(doc, part):
		with (
			mock.patch.object(module, "frappe", frappe),
			mock.patch.object(module.settings, "frappe", frappe),
		):
			return module.contractor_job_email(doc, part)

	text = module.ACCEPTED_SUBJECT if part == "subject" else module.ACCEPTED_MESSAGE

	return jinja2.Environment().from_string(text).render(doc=offer("Accepted"), contractor_job_email=call)


def test_the_job_email_is_the_email_template_of_support_settings_made_with_the_visits_fields():
	assert job_email("subject") == "Visit TASK-1"
	assert job_email("message") == "Please take visit TASK-1."


def test_with_no_template_in_support_settings_the_job_email_has_no_text():
	assert (job_email("subject", ""), job_email("message", "")) == ("", "")


@pytest.mark.parametrize(("status", "sent"), [("Accepted", True), ("Offered", False), ("Declined", False)])
def test_the_job_email_is_sent_for_an_accept_with_the_frappe_a_notification_condition_gets(status, sent):
	# Frappe evaluates a Notification's condition with a `frappe` that has only `utils`.
	frappe = SimpleNamespace(utils=fake_frappe().utils)

	assert bool(eval(module.ACCEPTED_CONDITION, {"doc": offer(status), "frappe": frappe})) is sent


@pytest.mark.parametrize(("template", "sent"), [("CT Contractor Job", True), ("", False)])
def test_the_job_email_goes_to_the_contractor_only_when_support_settings_names_a_template(template, sent):
	(recipient,) = module.ACCEPTED_RECIPIENTS
	context = {"doc": offer("Accepted"), "frappe": fake_frappe(template)}

	assert bool(eval(recipient["condition"], context)) is sent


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


# Frappe's Data field holds 140 characters unless a DocType says more (the Notification `subject`
# field says nothing more), and a migrate refuses a longer value. An install does not check it, so only a test can.
DATA_FIELD_LENGTH = 140


@pytest.mark.parametrize("subject", [module.OFFER_SUBJECT, module.ACCEPTED_SUBJECT])
def test_each_notification_subject_fits_a_data_field(subject):
	assert len(subject) <= DATA_FIELD_LENGTH

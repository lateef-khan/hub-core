# License: MIT

from unittest import mock

import pytest

from hub_erp.service.review import workflows as module


class Site:
	"""A site with Warranty Claim and Task and no Workflow: its roles, and the Workflows inserted on it."""

	def __init__(self, roles):
		self.roles = set(roles)
		self.workflows = []

	def exists(self, doctype, name):
		if doctype == "DocType":
			return True
		if doctype == "Role":
			return name in self.roles
		if doctype == "Workflow":
			return any(w["document_type"] == name["document_type"] for w in self.workflows)
		return True

	def get_doc(self, values):
		return mock.Mock(insert=lambda: self.workflows.append(values))


@pytest.fixture
def site():
	site = Site(roles=("Maintenance User", "Projects User"))
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.side_effect = site.exists
		frappe.get_doc.side_effect = site.get_doc
		frappe.flags.in_install = False
		site.flags = frappe.flags
		yield site


def roles_of(workflow):
	return sorted({row["allowed"] for row in workflow["transitions"]})


def test_a_reviewers_role_the_site_lacks_gets_no_row(site):
	assert module.apply_workflows() == ["Warranty Claim", "Task"]

	claim, task = site.workflows
	assert roles_of(claim) == ["Maintenance User"]
	assert sorted({row["allow_edit"] for row in claim["states"]}) == ["Maintenance User"]
	assert roles_of(task) == ["Projects User"]


def test_a_workflow_none_of_whose_roles_is_there_waits_for_a_later_run(site):
	site.roles = {"Maintenance User"}

	assert module.apply_workflows() == ["Warranty Claim"]

	site.roles.add("Projects User")

	assert module.apply_workflows() == ["Task"]


def test_no_workflow_is_made_while_hub_erp_installs(site):
	site.flags.in_install = "hub_erp"

	assert module.apply_workflows() == []
	assert site.workflows == []


def new_claim(state="Proposed"):
	return mock.Mock(
		doctype="Warranty Claim",
		get=lambda field: state if field == "workflow_state" else None,
		meta=mock.Mock(get_workflow=lambda: "Warranty Claim Review"),
	)


@pytest.mark.parametrize("user", ["support@example.com", "Administrator"])
def test_a_claim_a_person_makes_is_accepted_at_once(user):
	claim = new_claim()

	with mock.patch.object(module, "frappe") as frappe:
		frappe.session.user = user
		module.start_accepted(claim)

	claim.db_set.assert_called_once_with("workflow_state", "Open", update_modified=False)


def test_a_claim_an_ai_agent_makes_waits_in_proposed():
	claim = new_claim()

	with mock.patch.object(module, "frappe") as frappe:
		frappe.session.user = "hub-ai-phone-agent@erp.invalid"
		module.start_accepted(claim)

	claim.db_set.assert_not_called()

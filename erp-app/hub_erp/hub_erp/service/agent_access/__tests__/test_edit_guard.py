# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.agent_access import edit_guard


def _workflow(*rows):
	"""A Workflow whose states are `(state, allow_edit)` rows."""
	return SimpleNamespace(
		workflow_state_field="workflow_state",
		states=[SimpleNamespace(state=state, allow_edit=role) for state, role in rows],
	)


def _doc(is_new=False, workflow="Review"):
	return mock.MagicMock(**{"is_new.return_value": is_new, "meta.get_workflow.return_value": workflow})


@pytest.fixture
def site():
	"""The agent is signed in. The saved state of the record is `site.saved_state`."""
	with mock.patch.object(edit_guard, "frappe") as frappe:
		frappe.get_roles.return_value = ["Hub Agent", "All"]
		frappe.get_cached_doc.return_value = _workflow(
			("Proposed", "Maintenance User"), ("Open", "Maintenance User"), ("Open", "Hub Agent")
		)
		frappe.db.get_value.return_value = "Open"
		yield frappe


def test_the_agent_may_edit_in_a_state_that_names_its_role(site):
	edit_guard.refuse_agent_edit(_doc())
	site.throw.assert_not_called()


def test_the_agent_may_not_edit_in_a_state_that_names_only_people(site):
	site.db.get_value.return_value = "Proposed"
	edit_guard.refuse_agent_edit(_doc())
	site.throw.assert_called_once()


def test_the_refusal_is_a_permission_error_that_names_the_record_and_its_state(site):
	site.db.get_value.return_value = "Proposed"
	site.bold.side_effect = lambda text: text
	doc = _doc()
	doc.name = "TASK-0001"
	with mock.patch.object(edit_guard, "_", side_effect=lambda text: text):
		edit_guard.refuse_agent_edit(doc)
	message, error = site.throw.call_args.args
	assert error is site.PermissionError
	assert message.startswith("TASK-0001 is Proposed:")


def test_a_record_with_no_state_counts_as_the_first_state(site):
	site.db.get_value.return_value = None
	edit_guard.refuse_agent_edit(_doc())
	site.throw.assert_called_once()


@pytest.mark.parametrize(
	"roles, doc",
	[
		(["Maintenance User", "All"], _doc()),  # a person is not touched
		(["Hub Agent", "All"], _doc(is_new=True)),  # making a record is not editing one
		(["Hub Agent", "All"], _doc(workflow=None)),  # no Workflow, no state to read
	],
)
def test_it_lets_these_saves_through(site, roles, doc):
	site.get_roles.return_value = roles
	site.db.get_value.return_value = "Proposed"
	edit_guard.refuse_agent_edit(doc)
	site.throw.assert_not_called()

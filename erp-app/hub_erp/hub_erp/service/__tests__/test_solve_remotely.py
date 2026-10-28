# License: MIT

import html
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import solve_remotely as module


class Stop(Exception):
	"""What `frappe.throw` raises here."""


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "escape_html", side_effect=html.escape),
		mock.patch.object(module.claims, "has_open_work", return_value=False) as open_work,
	):
		frappe.whitelist = lambda *args, **kwargs: lambda function: function
		frappe.throw.side_effect = Stop
		frappe.db.get_value.return_value = 0
		issue = SimpleNamespace(
			name="ISS-1", status="Open", update=mock.Mock(), save=mock.Mock(), check_permission=mock.Mock()
		)
		frappe.get_doc.return_value = issue
		yield SimpleNamespace(frappe=frappe, issue=issue, open_work=open_work)


def test_the_issue_is_closed_with_what_solved_it_and_its_resolution_type(site):
	result = module.solve("ISS-1", "  Reset the console; the belt runs.  ", "Reset or setting")
	site.issue.check_permission.assert_called_once_with("write")
	site.issue.update.assert_called_once_with(
		{
			"status": "Closed",
			"resolution_details": "Reset the console; the belt runs.",
			"resolution_type": "Reset or setting",
		}
	)
	site.issue.save.assert_called_once_with()
	assert result == {"issue": "ISS-1", "status": "Open"}


def test_a_resolution_type_is_not_required(site):
	module.solve("ISS-1", "Told the customer how.")
	assert site.issue.update.call_args.args[0]["resolution_type"] is None
	site.frappe.db.get_value.assert_not_called()


def test_what_solved_it_is_written_as_text_not_as_markup(site):
	module.solve("ISS-1", "<script>x</script>")
	assert site.issue.update.call_args.args[0]["resolution_details"] == "&lt;script&gt;x&lt;/script&gt;"


@pytest.mark.parametrize("text", ["", "   ", None])
def test_a_case_needs_something_written_to_be_solved(site, text):
	with pytest.raises(Stop):
		module.solve("ISS-1", text)
	site.issue.save.assert_not_called()


@pytest.mark.parametrize("status", ["Resolved", "Closed"])
def test_a_case_that_is_over_is_not_solved_again(site, status):
	site.issue.status = status
	with pytest.raises(Stop):
		module.solve("ISS-1", "Done.")
	site.issue.save.assert_not_called()


def test_a_case_with_open_work_is_finished_by_that_work(site):
	site.open_work.return_value = True
	with pytest.raises(Stop):
		module.solve("ISS-1", "Done.")
	site.issue.save.assert_not_called()


@pytest.mark.parametrize("disabled", [None, 1])
def test_a_resolution_type_that_is_missing_or_disabled_is_refused(site, disabled):
	site.frappe.db.get_value.return_value = disabled
	with pytest.raises(Stop):
		module.solve("ISS-1", "Done.", "Gone")
	site.issue.save.assert_not_called()

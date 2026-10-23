# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.rma import lines as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "claims") as claims,
		mock.patch.object(module, "status_for") as status_for,
	):
		yield mock.Mock(frappe=frappe, claims=claims, status_for=status_for)


def rma(site, saved_status, new_status):
	site.frappe.get_doc.return_value = SimpleNamespace(status=saved_status, add_comment=mock.Mock())
	site.status_for.return_value = new_status


def test_an_rma_that_becomes_completed_asks_to_resolve_its_issue(site):
	rma(site, "Received", "Completed")
	module.refresh("RMA-1")
	site.frappe.db.set_value.assert_called_once_with("RMA", "RMA-1", "status", "Completed")
	site.claims.resolve_issue_of_rma.assert_called_once_with("RMA-1")


@pytest.mark.parametrize(("saved", "new"), [("Completed", "Completed"), ("Authorized", "Received")])
def test_an_rma_that_does_not_just_become_completed_leaves_its_issue_alone(site, saved, new):
	rma(site, saved, new)
	module.refresh("RMA-1")
	site.claims.resolve_issue_of_rma.assert_not_called()

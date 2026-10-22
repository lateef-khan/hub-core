# License: MIT

import importlib
import sys
import types
from unittest import mock

import pytest


@pytest.fixture
def controller():
	"""The Warranty Coverage controller, on a plain `Document` so its methods run with no site."""
	document = types.ModuleType("frappe.model.document")
	document.Document = type("Document", (), {})
	with mock.patch.dict(
		sys.modules, {"frappe.model": types.ModuleType("frappe.model"), "frappe.model.document": document}
	):
		sys.modules.pop("hub_erp.hub_core.doctype.warranty_coverage.warranty_coverage", None)
		module = importlib.import_module("hub_erp.hub_core.doctype.warranty_coverage.warranty_coverage")
		with (
			mock.patch.object(module.WarrantyCoverage, "fill_end_dates"),
			mock.patch.object(module.WarrantyCoverage, "check_dates"),
		):
			yield module.WarrantyCoverage
	sys.modules.pop("hub_erp.hub_core.doctype.warranty_coverage.warranty_coverage", None)


def coverage(controller, **values):
	doc = controller()
	doc.__dict__.update(values)
	return doc


def test_an_amended_coverage_drops_the_void_reason_of_the_one_it_replaces(controller):
	amended = coverage(controller, docstatus=0, amended_from="WC-1", void_reason="wrong end date")
	amended.validate()
	assert amended.void_reason is None


def test_a_submitted_coverage_keeps_the_reason_typed_to_void_it(controller):
	submitted = coverage(controller, docstatus=1, void_reason="returned", status=None)
	with mock.patch.object(controller, "status_now", return_value="Active"):
		submitted.validate()
	assert submitted.void_reason == "returned"

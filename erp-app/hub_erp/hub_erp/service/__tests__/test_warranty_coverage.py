# License: MIT

import importlib
import sys
import types
from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.types.default_components import DefaultComponents
from hub_erp.service.types.term import Term

DEFAULTS = DefaultComponents(parts="Parts", labor="Labor")


class Document:
	"""Frappe's `Document`, as far as the controller uses it: a child table row is appended with its `idx`."""

	def append(self, field, values):
		rows = self.__dict__.setdefault(field, [])
		rows.append(SimpleNamespace(idx=len(rows) + 1, **values))


@pytest.fixture
def module():
	"""The Warranty Coverage controller's module, on a plain `Document` so its methods run with no site."""
	document = types.ModuleType("frappe.model.document")
	document.Document = Document
	with mock.patch.dict(
		sys.modules, {"frappe.model": types.ModuleType("frappe.model"), "frappe.model.document": document}
	):
		sys.modules.pop("hub_erp.hub_erp.doctype.warranty_coverage.warranty_coverage", None)
		module = importlib.import_module("hub_erp.hub_erp.doctype.warranty_coverage.warranty_coverage")
		with (
			mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))),
			mock.patch.object(module, "_", side_effect=lambda text: text),
			mock.patch.object(module, "frappe") as frappe,
			mock.patch.object(module.terms, "default_components", return_value=DEFAULTS),
		):
			frappe.throw.side_effect = RuntimeError
			yield module
	sys.modules.pop("hub_erp.hub_erp.doctype.warranty_coverage.warranty_coverage", None)


@pytest.fixture
def controller(module):
	"""The controller with its date work off, for the tests of what `validate` does around it."""
	with (
		mock.patch.object(module.WarrantyCoverage, "fill_components"),
		mock.patch.object(module.WarrantyCoverage, "clear_lifetime_ends"),
		mock.patch.object(module.WarrantyCoverage, "check_dates"),
	):
		yield module.WarrantyCoverage


def coverage(controller, **values):
	doc = controller()
	doc.__dict__.update({"components": [], "use": None, "customer": None, **values})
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


# A model whose home-use terms give parts 3 years, labor 2 years and the frame for life, bought on 1 May 2026.
HOME_TERMS = [
	Term(component="Parts", days=1095),
	Term(component="Labor", days=730),
	Term(component="Frame", days=None, lifetime=True),
]


def made(module, terms=(), uses=(), use_types=None, customer_type=None, dealer=False, **values):
	doc = coverage(module.WarrantyCoverage, coverage_item="T85", start_date="2026-05-01", **values)
	with (
		mock.patch.object(module.terms, "terms_of", return_value=list(terms)) as terms_of,
		mock.patch.object(module.terms, "uses_of", return_value=list(uses)),
		mock.patch.object(module.terms, "use_types", return_value=use_types or {}),
		mock.patch.object(doc, "customer_type", return_value=customer_type),
		mock.patch.object(module, "is_dealer", return_value=dealer),
	):
		doc.fill_components()
		doc.clear_lifetime_ends()
	doc.terms_of = terms_of
	return doc


def ends(doc):
	return [(row.component, row.end_date, row.lifetime) for row in doc.components]


def test_a_new_coverage_takes_each_component_from_the_item_terms(module):
	doc = made(module, HOME_TERMS)
	assert ends(doc) == [
		("Parts", date(2029, 4, 30), 0),
		("Labor", date(2028, 4, 30), 0),
		("Frame", None, 1),
	]


def test_with_no_use_the_coverage_takes_the_first_use_the_terms_name(module):
	doc = made(module, HOME_TERMS, uses=["Home", "Business"])
	assert doc.use == "Home"
	doc.terms_of.assert_called_once_with("T85", "Home")


def test_with_no_use_a_company_buyer_gets_the_use_for_companies(module):
	doc = made(
		module,
		HOME_TERMS,
		uses=["Home", "Business"],
		use_types={"Business": "Company", "Home": "Individual"},
		customer_type="Company",
		customer="Gym Co",
	)
	assert doc.use == "Business"
	doc.terms_of.assert_called_once_with("T85", "Business")


def test_with_no_use_a_dealer_gets_the_first_use_whatever_its_customer_type_is(module):
	doc = made(
		module,
		HOME_TERMS,
		uses=["Home", "Business"],
		use_types={"Business": "Company", "Home": "Individual"},
		customer_type="Company",
		dealer=True,
		customer="Fitness Outlet",
	)
	assert doc.use == "Home"
	doc.terms_of.assert_called_once_with("T85", "Home")


def test_a_use_the_item_terms_do_not_name_is_refused(module):
	with pytest.raises(RuntimeError):
		made(module, HOME_TERMS, uses=["Home", "Business"], use="Rental")


def test_a_lifetime_component_has_no_end_date(module):
	doc = made(
		module, components=[SimpleNamespace(idx=1, component="Parts", end_date="2030-01-01", lifetime=1)]
	)
	assert doc.components[0].end_date is None


def test_a_coverage_whose_item_gives_nothing_is_refused(module):
	doc = made(module)
	with pytest.raises(RuntimeError):
		doc.check_dates()
	module.frappe.throw.assert_called_once_with("T85 gives no warranty. Add a Component.")


def test_a_component_with_no_end_and_no_lifetime_is_refused(module):
	doc = made(module, components=[SimpleNamespace(idx=1, component="Deck", end_date=None, lifetime=0)])
	with pytest.raises(RuntimeError):
		doc.check_dates()
	module.frappe.throw.assert_called_once_with("Row 1 of Components: set an End Date or tick Lifetime.")


def test_a_component_that_ends_before_the_start_is_refused(module):
	doc = made(
		module, components=[SimpleNamespace(idx=1, component="Deck", end_date="2026-04-30", lifetime=0)]
	)
	with pytest.raises(RuntimeError):
		doc.check_dates()


def test_a_coverage_is_expired_once_its_last_component_has_ended(module):
	doc = made(module, HOME_TERMS[:2])
	with mock.patch.object(module, "nowdate", return_value="2029-04-30"):
		assert doc.status_now() == "Active"
	with mock.patch.object(module, "nowdate", return_value="2029-05-01"):
		assert doc.status_now() == "Expired"


def test_a_coverage_with_a_lifetime_component_stays_active_after_its_dates(module):
	doc = made(module, HOME_TERMS)
	with mock.patch.object(module, "nowdate", return_value="2040-01-01"):
		assert doc.status_now() == "Active"

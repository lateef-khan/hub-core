# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import terms as module


@pytest.fixture
def frappe():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.throw.side_effect = RuntimeError
		yield frappe


def item(*rows):
	return SimpleNamespace(
		get=lambda field: [
			SimpleNamespace(idx=index, component=component, use=use, days=days, lifetime=lifetime)
			for index, (component, use, days, lifetime) in enumerate(rows, start=1)
		]
	)


def test_a_component_with_two_rows_for_the_same_use_is_refused(frappe):
	with pytest.raises(RuntimeError):
		module.check_terms(item(("Motor", "Residential", 0, 1), ("Motor", "Residential", 1825, 0)))
	frappe.throw.assert_called_once_with("Row 2 of Warranty Terms: Motor has a row for Residential already.")


def test_a_component_may_have_a_row_for_each_use_and_one_for_any(frappe):
	module.check_terms(
		item(("Motor", "Residential", 0, 1), ("Motor", "Commercial", 1825, 0), ("Motor", None, 365, 0))
	)
	frappe.throw.assert_not_called()


def test_a_lifetime_row_keeps_no_days(frappe):
	doc = item(("Frame", None, 3650, 1))
	rows = doc.get("warranty_terms")
	doc.get = lambda field: rows
	module.check_terms(doc)
	assert rows[0].days == 0


@pytest.fixture
def seeding(frappe):
	site = mock.Mock(seeded=None, components={}, made=[])
	frappe.db.get_default.side_effect = lambda key: site.seeded
	frappe.db.set_default.side_effect = lambda key, value: setattr(site, "seeded", value)
	frappe.db.exists.side_effect = lambda doctype, name: name in site.components
	frappe.db.get_value.side_effect = lambda doctype, filters, field: next(
		(
			name
			for name, values in site.components.items()
			if values["kind"] == filters["kind"] and values["is_default"]
		),
		None,
	)
	frappe.get_doc.side_effect = lambda values: mock.Mock(
		insert=lambda **_: site.components.update({values["component_name"]: values})
	)
	return site


def test_a_new_site_gets_parts_and_labor_each_the_default_of_its_kind(seeding):
	assert module.seed_components() == ["Parts", "Labor"]
	assert {name: (values["kind"], values["is_default"]) for name, values in seeding.components.items()} == {
		"Parts": ("Parts", 1),
		"Labor": ("Labor", 1),
	}


def test_the_seed_runs_once(seeding):
	module.seed_components()
	seeding.components.clear()
	assert module.seed_components() == []


def test_a_company_that_made_its_own_default_keeps_it(seeding):
	seeding.components["Labour"] = {"kind": "Labor", "is_default": 1}
	module.seed_components()
	assert seeding.components["Labor"]["is_default"] == 0
	assert seeding.components["Parts"]["is_default"] == 1


def test_a_kind_with_no_default_is_refused_when_one_is_needed(frappe):
	frappe.db.get_value.side_effect = lambda doctype, filters, field: (
		"Parts" if filters["kind"] == "Parts" else None
	)
	assert module.default_components().labor is None
	with pytest.raises(RuntimeError):
		module.default_components(required=True)


# Item Groups as a company might set them up: AC Motors under Motors, under Spare Parts; the Motor component lists Motors.
ANCESTORS = {
	"AC Motors": ["Motors", "Spare Parts", "All Item Groups"],
	"Belts": ["Spare Parts", "All Item Groups"],
}


@pytest.fixture
def groups(frappe):
	frappe.db.get_value.return_value = "Parts"
	frappe.get_cached_value.side_effect = lambda doctype, name, field: {
		"P-MOTOR": "AC Motors",
		"P-BELT": "Belts",
	}.get(name)
	frappe.get_all.side_effect = lambda doctype, filters, **_: [
		(group, component) for group, component in (("Motors", "Motor"),) if group in filters["item_group"][1]
	]
	with mock.patch.object(
		module, "get_ancestors_of", side_effect=lambda doctype, name, **_: ANCESTORS[name]
	):
		yield frappe


def test_a_part_in_a_group_under_a_listed_group_falls_under_its_component(groups):
	assert module.component_of_item("P-MOTOR") == "Motor"


def test_a_part_in_no_listed_group_falls_under_the_default_parts(groups):
	assert module.component_of_item("P-BELT") == "Parts"
	assert module.component_of_item("P-NO-GROUP") == "Parts"

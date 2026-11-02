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

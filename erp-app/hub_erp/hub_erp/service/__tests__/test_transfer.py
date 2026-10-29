# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import transfer as module


@pytest.fixture
def site():
	"""A Serial No that Jane Alvarez owns, with a submitted coverage, and the user may change it."""
	site = mock.Mock(unit=SimpleNamespace(customer="Jane Alvarez", warehouse=None), exists={})
	site.unit.check_permission = mock.Mock()
	site.unit.save = mock.Mock()
	site.unit.add_comment = mock.Mock()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "coverage") as coverage,
		mock.patch.object(module, "installation") as installation,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.get_doc.return_value = site.unit
		frappe.db.exists.side_effect = lambda doctype, *_a: True
		frappe.throw.side_effect = RuntimeError
		site.frappe, site.coverage, site.installation = frappe, coverage, installation
		yield site


def test_a_blank_reason_is_refused(site):
	with pytest.raises(RuntimeError):
		module.transfer_unit("SN-1", "Ken Wu", "  ")
	with pytest.raises(RuntimeError):
		module.void_warranty("SN-1", "")
	site.coverage.transfer.assert_not_called()
	site.coverage.void_serial.assert_not_called()


def test_a_customer_that_does_not_exist_is_refused(site):
	site.frappe.db.exists.side_effect = lambda doctype, *_a: doctype != "Customer"
	with pytest.raises(RuntimeError):
		module.transfer_unit("SN-1", "Nobody", "Sold on")
	site.coverage.transfer.assert_not_called()


@pytest.mark.parametrize(
	"unit",
	[
		{"customer": None},
		{"warehouse": "Stores - SC"},
		{"customer": "Ken Wu"},
	],
	ids=["no owner", "in stock", "already the owner"],
)
def test_a_unit_that_cannot_change_hands_is_refused(site, unit):
	for field, value in unit.items():
		setattr(site.unit, field, value)
	with pytest.raises(RuntimeError):
		module.transfer_unit("SN-1", "Ken Wu", "Sold on")
	site.coverage.transfer.assert_not_called()


def test_a_transfer_takes_the_coverage_to_the_new_owner_and_says_who_gave_what(site):
	site.coverage.transfer.return_value = ["WC-2"]
	site.coverage.transfer.side_effect = lambda *_a: setattr(site.unit, "customer", "Ken Wu") or ["WC-2"]
	assert module.transfer_unit("SN-1", "Ken Wu", "Sold on") == {
		"serial_no": "SN-1",
		"customer": "Ken Wu",
		"coverages": ["WC-2"],
	}
	site.coverage.transfer.assert_called_once_with("SN-1", "Ken Wu", "Sold on")
	site.unit.save.assert_not_called()
	site.unit.add_comment.assert_called_once_with(
		"Info", "Moved from {0} to {1}. {2}".format("Jane Alvarez", "Ken Wu", "Sold on")
	)


def test_a_unit_with_no_coverage_left_changes_owner_by_hand(site):
	site.coverage.transfer.return_value = []
	module.transfer_unit("SN-1", "Ken Wu", "Sold on")
	assert site.unit.customer == "Ken Wu"
	site.unit.save.assert_called_once_with()


def test_a_transfer_forgets_the_old_owners_installation(site):
	site.coverage.transfer.return_value = []
	module.transfer_unit("SN-1", "Ken Wu", "Sold on")
	site.installation.forget_if_moved.assert_called_once_with("SN-1")


def test_a_unit_with_no_warranty_has_none_to_void(site):
	site.frappe.db.exists.side_effect = lambda doctype, *_a: False
	with pytest.raises(RuntimeError):
		module.void_warranty("SN-1", "Bought used")
	site.coverage.void_serial.assert_not_called()


def test_void_warranty_voids_every_coverage_with_the_reason(site):
	site.coverage.void_serial.return_value = ["WC-1", "WC-2"]
	assert module.void_warranty("SN-1", " Bought used ") == {"serial_no": "SN-1", "voided": ["WC-1", "WC-2"]}
	site.coverage.void_serial.assert_called_once_with("SN-1", "Bought used")
	site.unit.add_comment.assert_called_once_with("Info", "Warranty voided. {0}".format("Bought used"))

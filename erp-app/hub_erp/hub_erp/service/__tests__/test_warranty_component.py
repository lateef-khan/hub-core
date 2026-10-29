# License: MIT

import importlib
import sys
import types
from types import SimpleNamespace
from unittest import mock

import pytest

MODULE = "hub_erp.hub_erp.doctype.warranty_component.warranty_component"


@pytest.fixture
def module():
	"""The Warranty Component controller's module, on a plain `Document` so its methods run with no site."""
	document = types.ModuleType("frappe.model.document")
	document.Document = type("Document", (), {})
	with mock.patch.dict(
		sys.modules, {"frappe.model": types.ModuleType("frappe.model"), "frappe.model.document": document}
	):
		sys.modules.pop(MODULE, None)
		module = importlib.import_module(MODULE)
		with (
			mock.patch.object(module, "frappe") as frappe,
			mock.patch.object(module, "_", side_effect=lambda text: text),
		):
			frappe.throw.side_effect = RuntimeError
			yield module
	sys.modules.pop(MODULE, None)


def component(module, before=None, **values):
	doc = module.WarrantyComponent()
	doc.__dict__.update({"name": "Parts", "kind": "Parts", "is_default": 1, **values})
	doc.get_doc_before_save = lambda: before and SimpleNamespace(**before)
	return doc


def test_the_default_cannot_be_unticked(module):
	with pytest.raises(RuntimeError):
		component(module, before={"is_default": 1, "kind": "Parts"}, is_default=0).validate()


def test_the_default_cannot_move_to_the_other_kind(module):
	with pytest.raises(RuntimeError):
		component(module, before={"is_default": 1, "kind": "Parts"}, kind="Labor").validate()


def test_ticking_the_default_unticks_the_other_of_its_kind(module):
	module.frappe.get_all.return_value = ["Parts"]
	component(module, name="Spare parts").on_update()
	module.frappe.get_all.assert_called_once_with(
		"Warranty Component",
		filters={"kind": "Parts", "is_default": 1, "name": ("!=", "Spare parts")},
		pluck="name",
	)
	module.frappe.db.set_value.assert_called_once_with("Warranty Component", "Parts", "is_default", 0)


def test_the_default_cannot_be_deleted(module):
	with pytest.raises(RuntimeError):
		component(module).on_trash()


def test_another_component_can_be_deleted(module):
	component(module, name="Deck", is_default=0).on_trash()
	module.frappe.throw.assert_not_called()

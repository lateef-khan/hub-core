# License: MIT

import sys
import types
from unittest import mock

import pytest

from hub_erp.shop.guest import visitor_party as module


class Doc(dict):
	"""A new document as `frappe.new_doc` gives it: no name until it is saved."""

	def __init__(self, doctype):
		super().__init__(doctype=doctype, name=None)
		self.insert = mock.Mock()
		self.save = mock.Mock()

	__getattr__ = dict.get


@pytest.fixture
def webshop():
	"""Webshop's modules that call `get_party`, with a stand-in that keeps its calls, signed in as "Guest"."""
	calls = []

	def get_party(user=None):
		calls.append(user)
		return "webshop's party"

	modules = {name: types.ModuleType(name) for name in module.MODULES}
	for holder in modules.values():
		holder.get_party = get_party
	with mock.patch.dict(sys.modules, modules), mock.patch.object(module, "frappe") as frappe:
		frappe.new_doc.side_effect = Doc
		frappe.session.user = "Guest"
		module.install()
		yield types.SimpleNamespace(
			calls=calls, frappe=frappe, modules=modules, get_party=modules[module.MODULES[0]].get_party
		)


def test_a_visitor_who_is_not_signed_in_gets_a_customer_that_is_never_saved(webshop):
	party = webshop.get_party()
	assert (party.doctype, party.name, party.customer_name) == ("Customer", None, "Guest")
	party.insert.assert_not_called()
	party.save.assert_not_called()
	assert webshop.calls == []


def test_asking_for_the_guest_user_by_name_gets_the_unsaved_customer_too(webshop):
	webshop.frappe.session.user = "Administrator"
	assert webshop.get_party("Guest").name is None
	assert webshop.calls == []


def test_a_signed_in_user_and_a_guest_shopper_get_webshops_own_party(webshop):
	webshop.frappe.session.user = "jane@example.com"
	assert webshop.get_party() == "webshop's party"
	assert webshop.get_party("5f2c9a41b7e3d8c6a0f1e2d3@guest.invalid") == "webshop's party"
	assert webshop.calls == [None, "5f2c9a41b7e3d8c6a0f1e2d3@guest.invalid"]


def test_every_module_that_calls_get_party_gets_the_same_wrapped_one(webshop):
	assert len({id(holder.get_party) for holder in webshop.modules.values()}) == 1


def test_installing_twice_wraps_once(webshop):
	module.install()
	webshop.frappe.session.user = "jane@example.com"
	assert webshop.modules[module.MODULES[1]].get_party is webshop.get_party
	webshop.get_party()
	assert webshop.calls == [None]


def test_install_does_nothing_on_a_bench_without_webshop():
	with mock.patch.dict(sys.modules, {"webshop": None}):
		module.install()

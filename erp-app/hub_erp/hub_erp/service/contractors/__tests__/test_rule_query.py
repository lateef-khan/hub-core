# License: MIT
"""The search of the Contractor Explorer's Assignment Rule filter: the "Offer in Turn" rules to contractors, for anyone
who may open the page."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.search.__tests__.fake_site import like
from hub_erp.service.contractors import api as module


class Denied(Exception):
	pass


@pytest.fixture
def site():
	page = SimpleNamespace(is_permitted=mock.Mock(return_value=True))
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "cint", lambda value: int(value or 0)),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.PermissionError = Denied
		frappe.throw.side_effect = lambda message, exc: (_ for _ in ()).throw(exc(message))
		frappe.get_doc.side_effect = lambda doctype, name: (
			page if (doctype, name) == ("Page", "contractor-explorer") else None
		)
		frappe.get_all.return_value = [("Austin rule",)]
		yield SimpleNamespace(frappe=frappe, page=page)


def test_a_user_who_may_open_the_explorer_gets_the_matching_offer_rules_to_contractors(site):
	found = module.rule_query("Assignment Rule", "Aus", "name", "20", "10", {})

	assert found == [("Austin rule",)]
	site.frappe.get_all.assert_called_once_with(
		"Assignment Rule",
		filters={
			"rule": "Offer in Turn",
			"offer_party_type": "Supplier",
			"document_type": "Task",
			"name": ("like", "%Aus%"),
		},
		fields=["name"],
		order_by="name asc",
		limit_start=20,
		limit_page_length=10,
		as_list=True,
	)


def test_a_user_who_may_not_open_the_explorer_is_refused(site):
	site.page.is_permitted.return_value = False

	with pytest.raises(Denied):
		module.rule_query("Assignment Rule", "", "name", 0, 20, {})

	site.frappe.get_all.assert_not_called()


def test_an_underscore_in_the_search_is_matched_as_typed(site):
	module.rule_query("Assignment Rule", "Zone_1", "name", 0, 20, {})

	pattern = site.frappe.get_all.call_args.kwargs["filters"]["name"][1]
	assert like("Austin Zone_1", pattern) and not like("Austin ZoneX1", pattern)

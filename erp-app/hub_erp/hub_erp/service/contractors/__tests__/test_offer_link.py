# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import offer_flow
from hub_erp.service.contractors import offer_link as module

NOW = 1_000_000
EXP = str(NOW + 10)


def sign(params):
	"""Stands in for the framework's get_signed_params: the signature depends on every parameter."""
	query = "&".join(f"{key}={value}" for key, value in params.items())
	return f"{query}&_signature=SIG({query})"


def signature(offer, action, exp):
	return sign({"offer": offer, "action": action, "exp": exp}).rpartition("&_signature=")[2]


@pytest.fixture
def site():
	"""A contractor with the Accept link of OFFER-1, still Offered."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_signed_params", side_effect=sign),
		mock.patch.object(module, "get_url", side_effect=lambda path: "https://erp.test" + path),
		mock.patch.object(module, "time") as clock,
		mock.patch.object(module, "cint", lambda value: int(value or 0)),
	):
		clock.time.return_value = NOW
		frappe.form_dict = {"_signature": signature("OFFER-1", "accept", EXP)}
		statuses = {"OFFER-1": offer_flow.OFFERED}
		frappe.db.get_value.side_effect = lambda doctype, name, field: statuses.get(name)
		yield SimpleNamespace(frappe=frappe, clock=clock, statuses=statuses)


def test_the_links_are_signed_for_the_offer_the_action_and_the_expiry(site):
	found = module.links("OFFER-1", 1_000_010)
	assert found == {
		"accept_url": "https://erp.test/contractor-offer?offer=OFFER-1&action=accept&exp=1000010"
		"&_signature=SIG(offer=OFFER-1&action=accept&exp=1000010)",
		"decline_url": "https://erp.test/contractor-offer?offer=OFFER-1&action=decline&exp=1000010"
		"&_signature=SIG(offer=OFFER-1&action=decline&exp=1000010)",
	}


def test_a_valid_link_of_an_open_offer_may_answer(site):
	assert module.state("OFFER-1", "accept", EXP) == offer_flow.LINK_OK


@pytest.mark.parametrize(
	("offer", "action", "exp"),
	[
		("OFFER-2", "accept", EXP),
		("OFFER-1", "decline", EXP),
		("OFFER-1", "accept", str(NOW + 999)),
		("OFFER-1", "delete", EXP),
		("OFFER-1", "accept", "soon"),
	],
)
def test_a_link_changed_in_any_part_is_invalid(site, offer, action, exp):
	site.statuses["OFFER-2"] = offer_flow.OFFERED
	assert module.state(offer, action, exp) == offer_flow.LINK_INVALID


def test_a_link_with_no_signature_is_invalid(site):
	site.frappe.form_dict = {}
	assert module.state("OFFER-1", "accept", EXP) == offer_flow.LINK_INVALID


def test_a_link_of_an_offer_that_is_gone_is_invalid(site):
	del site.statuses["OFFER-1"]
	assert module.state("OFFER-1", "accept", EXP) == offer_flow.LINK_INVALID


def test_a_used_link_and_an_expired_one_say_so(site):
	site.statuses["OFFER-1"] = offer_flow.ACCEPTED
	assert module.state("OFFER-1", "accept", EXP) == offer_flow.LINK_USED
	site.statuses["OFFER-1"] = offer_flow.OFFERED
	site.clock.time.return_value = NOW + 10
	assert module.state("OFFER-1", "accept", EXP) == offer_flow.LINK_EXPIRED


def test_a_notification_gets_the_links_of_its_offer_signed_with_the_offers_expiry(site):
	offer = SimpleNamespace(name="OFFER-7", get=lambda field: {"link_expires": 1_000_010}.get(field))
	assert module.contractor_offer_links(offer) == module.links("OFFER-7", 1_000_010)
	assert module.contractor_offer_links(offer)["decline_url"].startswith(
		"https://erp.test/contractor-offer?offer=OFFER-7&action=decline&exp=1000010&"
	)

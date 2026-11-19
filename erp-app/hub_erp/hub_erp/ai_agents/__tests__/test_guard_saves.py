# License: MIT
"""Guards G3 and G4: no share reaches an agent user, and an agent user holds exactly its own role."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ai_agents import guard

AGENT = "hub-ai-mail-drafter@erp.invalid"


@pytest.fixture
def frappe():
	with mock.patch.object(guard, "frappe") as frappe:
		yield frappe


def _share(user, everyone=0):
	return SimpleNamespace(user=user, everyone=everyone, share_doctype="Customer", share_name="CUST-0001")


def test_a_share_to_an_agent_user_is_refused(frappe):
	guard.refuse_share_to_agent(_share(AGENT))

	frappe.throw.assert_called_once()
	assert frappe.throw.call_args.args[1] is frappe.PermissionError


@pytest.mark.parametrize("share", [_share("jane@example.com"), _share(None, everyone=1)])
def test_a_share_to_a_person_or_to_everyone_is_left_to_frappe(frappe, share):
	guard.refuse_share_to_agent(share)

	frappe.throw.assert_not_called()


def _user(name, *roles):
	return SimpleNamespace(name=name, roles=[SimpleNamespace(role=role) for role in roles])


def test_an_agent_user_with_exactly_its_own_role_is_saved(frappe):
	guard.keep_own_role(_user(AGENT, "Hub AI mail-drafter"))

	frappe.throw.assert_not_called()


@pytest.mark.parametrize(
	"roles",
	[
		("Hub AI mail-drafter", "System Manager"),
		("Hub AI guest",),
		("Sales User",),
		(),
	],
)
def test_an_agent_user_with_any_other_roles_is_refused(frappe, roles):
	guard.keep_own_role(_user(AGENT, *roles))

	frappe.throw.assert_called_once()
	assert frappe.throw.call_args.args[1] is frappe.PermissionError


def test_a_person_may_hold_any_roles(frappe):
	guard.keep_own_role(_user("jane@example.com", "Hub AI mail-drafter", "System Manager"))

	frappe.throw.assert_not_called()

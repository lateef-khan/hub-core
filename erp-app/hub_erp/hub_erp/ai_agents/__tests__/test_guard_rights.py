# License: MIT
"""Guard G2: an agent user reads only what its own role's rows grant. Frappe's automatic roles give it nothing."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ai_agents import guard

AGENT = "hub-ai-mail-drafter@erp.invalid"
ROLE = "Hub AI mail-drafter"
STAFF = "jane@example.com"
AUTOMATIC = ("Guest", "All", "Desk User")
# Permission rows at level 0, as Role Permissions Manager keeps them. Desk User's rows are Frappe's own (note.json).
ROWS = (
	{"parent": "Note", "role": "Desk User", "read": 1},
	{"parent": "Contact", "role": "All", "read": 1, "write": 1, "if_owner": 1},
	{"parent": "Customer", "role": ROLE, "read": 1},
	{"parent": "Address", "role": ROLE, "read": 1, "if_owner": 1},
	{"parent": "Note", "role": "Sales User", "read": 1},
)


@pytest.fixture
def site():
	"""A site with `ROWS`. Each user holds the roles in `site.roles`, plus Frappe's automatic ones."""
	roles = {AGENT: [ROLE], STAFF: ["Sales User"]}

	def get_roles(user=None, with_standard=True):
		return roles[user] + (list(AUTOMATIC) if with_standard else [])

	def get_valid_perms(doctype=None, user=None, roles=None):
		# Frappe's: no roles given means every role of the user, the automatic ones too.
		roles = roles or get_roles(user)
		return [row for row in ROWS if row["parent"] == doctype and row["role"] in roles]

	with (
		mock.patch.object(guard, "get_roles", side_effect=get_roles),
		mock.patch.object(guard, "get_valid_perms", side_effect=get_valid_perms),
		mock.patch.object(guard, "frappe") as frappe,
	):
		frappe.session.user = AGENT
		yield SimpleNamespace(roles=roles, frappe=frappe)


def _doc(doctype):
	return SimpleNamespace(doctype=doctype, name=f"{doctype}-0001", owner="Administrator")


def test_an_agent_reads_a_record_its_own_role_may_read(site):
	assert guard.has_permission(_doc("Customer"), "read", AGENT) is True
	assert guard.query_conditions(AGENT, doctype="Customer") == ""


@pytest.mark.parametrize("doctype", ["Note", "Contact", "Item"])
def test_a_right_of_an_automatic_role_gives_an_agent_nothing(site, doctype):
	assert guard.has_permission(_doc(doctype), "read", AGENT) is False
	assert guard.query_conditions(AGENT, doctype=doctype) == "1=0"


def test_an_agent_has_only_the_rights_its_row_holds(site):
	assert guard.has_permission(_doc("Customer"), "write", AGENT) is False


def test_a_read_right_lets_an_agent_select_too(site):
	assert guard.has_permission(_doc("Customer"), "select", AGENT) is True


def test_an_if_owner_row_gives_an_agent_nothing_because_an_agent_makes_no_record(site):
	assert guard.has_permission(_doc("Address"), "read", AGENT) is False
	assert guard.query_conditions(AGENT, doctype="Address") == "1=0"


def test_an_agent_user_that_lost_its_role_reads_nothing(site):
	site.roles[AGENT] = []

	assert guard.has_permission(_doc("Customer"), "read", AGENT) is False
	assert guard.query_conditions(AGENT, doctype="Customer") == "1=0"


def test_the_signed_in_user_is_checked_when_frappe_names_none(site):
	assert guard.has_permission(_doc("Note"), "read") is False


def test_a_person_keeps_every_right_frappe_gives_them(site):
	site.frappe.session.user = STAFF

	assert guard.has_permission(_doc("Note"), "read", STAFF) is True
	assert guard.query_conditions(STAFF, doctype="Note") == ""

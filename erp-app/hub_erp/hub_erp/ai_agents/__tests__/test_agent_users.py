# License: MIT
"""The "AI agents" step of site setup: each agent's user, role and key, made only when missing."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ai_agents import agent_users
from hub_erp.hub_api.types.api_pair import ApiPair
from hub_erp.shared.types.setup_error import SetupError

MAIL = "hub-ai-mail-drafter@erp.invalid"
MAIL_ROLE = "Hub AI mail-drafter"


def test_the_agents_and_the_pairs_secrets_hold_are_read_from_the_environment():
	environ = {
		"AI_AGENTS": "guest ERPNEXT_AGENT_AUTH_GUEST\nmail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\n",
		"ERPNEXT_AGENT_AUTH_GUEST": "token guest-key:guest-secret",
		"ERPNEXT_AGENT_AUTH_MAIL_DRAFTER": "",
		"AI_AGENT_ROTATE": "",
	}

	assert agent_users.load_agents(environ, []) == {
		"guest": ApiPair("guest-key", "guest-secret"),
		"mail-drafter": None,
	}


def test_an_empty_agent_list_means_no_agents_and_a_missing_one_means_the_step_was_not_given_one():
	assert agent_users.load_agents({"AI_AGENTS": ""}, []) == {}
	assert agent_users.load_agents({}, []) is None


def test_the_agents_of_hub_erp_agents_join_those_of_agents_yaml_each_once_with_the_pair_secrets_hold():
	environ = {
		"AI_AGENTS": "guest ERPNEXT_AGENT_AUTH_GUEST\nmail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\n",
		"ERPNEXT_AGENT_AUTH_GUEST": "token guest-key:guest-secret",
		"ERPNEXT_AGENT_AUTH_MAIL_DRAFTER": "token mail-key:mail-secret",
		"ERPNEXT_AGENT_AUTH_HELPER": "",
	}

	agents = agent_users.load_agents(environ, ["mail-drafter", "helper"])

	assert agents == {
		"mail-drafter": ApiPair("mail-key", "mail-secret"),
		"helper": None,
		"guest": ApiPair("guest-key", "guest-secret"),
	}


def test_an_agent_of_hub_erp_agents_and_one_of_agents_yaml_that_give_one_key_stop_setup():
	environ = {"AI_AGENTS": "mail_drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\n"}

	with pytest.raises(SetupError) as stopped:
		agent_users.load_agents(environ, ["mail-drafter"])

	assert str(stopped.value) == (
		"The agent mail-drafter of hub_erp_agents and the agent mail_drafter of agents.yaml give the same key name "
		"ERPNEXT_AGENT_AUTH_MAIL_DRAFTER. Give one of them another name."
	)


def test_two_agents_of_agents_yaml_that_give_one_key_are_both_named_as_agents_of_agents_yaml():
	environ = {
		"AI_AGENTS": "mail_drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\nmail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\n"
	}

	with pytest.raises(SetupError) as stopped:
		agent_users.load_agents(environ, [])

	assert str(stopped.value).startswith(
		"The agent mail_drafter of agents.yaml and the agent mail-drafter of agents.yaml give the same key name"
	)


def test_the_agent_named_for_a_new_key_loses_its_known_pair_so_the_step_makes_a_new_one():
	environ = {
		"AI_AGENTS": "guest ERPNEXT_AGENT_AUTH_GUEST\nmail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\n",
		"ERPNEXT_AGENT_AUTH_GUEST": "token guest-key:guest-secret",
		"ERPNEXT_AGENT_AUTH_MAIL_DRAFTER": "token mail-key:mail-secret",
		"AI_AGENT_ROTATE": "mail-drafter",
	}

	assert agent_users.load_agents(environ, []) == {
		"guest": ApiPair("guest-key", "guest-secret"),
		"mail-drafter": None,
	}


def test_a_new_key_for_an_agent_the_list_does_not_have_stops_setup():
	environ = {"AI_AGENTS": "guest ERPNEXT_AGENT_AUTH_GUEST\n", "AI_AGENT_ROTATE": "mail-drafter"}

	with pytest.raises(SetupError, match="AI_AGENT_ROTATE names mail-drafter"):
		agent_users.load_agents(environ, [])


class Site:
	"""Users and roles in memory, as `frappe` and `make_missing_roles` would keep them on a site."""

	def __init__(self):
		self.roles = set()
		self.users = {}
		self.made_roles = []
		self.hashes = iter(f"hash-{n}" for n in range(1, 100))

	def add_user(self, name, roles, enabled=1, pair=None):
		user = SimpleNamespace(
			name=name,
			enabled=enabled,
			roles=[SimpleNamespace(role=role) for role in roles],
			api_key=pair.key if pair else None,
			api_secret=pair.secret if pair else None,
			send_welcome_email=0,
			saved=0,
		)
		user.save = lambda: setattr(user, "saved", user.saved + 1)
		self.users[name] = user
		return user

	def insert_user(self, new):
		user = self.add_user(new["email"], [row["role"] for row in new["roles"]])
		user.send_welcome_email = new["send_welcome_email"]

	def get_doc(self, doctype_or_dict, name=None):
		if isinstance(doctype_or_dict, dict):
			return SimpleNamespace(insert=lambda **_: self.insert_user(doctype_or_dict))

		return self.users[name]

	def exists(self, doctype, name):
		return name in (self.users if doctype == "User" else self.roles)

	def get_all(self, doctype, filters=None, pluck=None):
		return [name for name, user in self.users.items() if user.enabled]

	def make_missing_roles(self, names):
		made = [name for name in names if name not in self.roles]
		self.roles.update(made)
		self.made_roles.extend(made)
		return made


@pytest.fixture
def site():
	site = Site()
	with (
		mock.patch.object(agent_users, "frappe") as frappe,
		mock.patch.object(agent_users, "make_missing_roles", side_effect=site.make_missing_roles),
		mock.patch.object(
			agent_users,
			"get_decrypted_password",
			side_effect=lambda doctype, name, field, raise_exception=True: site.users[name].api_secret,
		),
	):
		frappe.get_doc.side_effect = site.get_doc
		frappe.db.exists.side_effect = site.exists
		frappe.get_all.side_effect = site.get_all
		frappe.generate_hash.side_effect = lambda length: next(site.hashes)
		yield site


def test_a_new_agent_gets_its_role_with_desk_access_its_user_with_that_one_role_and_a_new_key(site):
	pairs = agent_users.ensure_agent_users({"mail-drafter": None})

	assert site.made_roles == [MAIL_ROLE]
	user = site.users[MAIL]
	assert [row.role for row in user.roles] == [MAIL_ROLE]
	assert (user.enabled, user.send_welcome_email) == (1, 0)
	assert pairs == {"mail-drafter": ApiPair("hash-1", "hash-2")}
	assert (user.api_key, user.api_secret) == ("hash-1", "hash-2")


def test_an_agent_whose_user_holds_the_known_pair_is_left_as_it_is_even_when_an_admin_turned_it_off(site):
	site.roles.add(MAIL_ROLE)
	user = site.add_user(MAIL, [MAIL_ROLE], enabled=0, pair=ApiPair("k", "s"))

	pairs = agent_users.ensure_agent_users({"mail-drafter": ApiPair("k", "s")})

	assert pairs == {}
	assert (user.enabled, user.saved) == (0, 0)
	assert site.made_roles == []


@pytest.mark.parametrize("known", [None, ApiPair("k", "wrong"), ApiPair("wrong", "s")])
def test_a_pair_that_is_not_the_users_is_replaced_and_nothing_else_changes(site, known):
	site.roles.add(MAIL_ROLE)
	user = site.add_user(MAIL, [MAIL_ROLE], enabled=0, pair=ApiPair("k", "s"))

	pairs = agent_users.ensure_agent_users({"mail-drafter": known})

	assert pairs == {"mail-drafter": ApiPair("hash-1", "hash-2")}
	assert (user.api_key, user.api_secret, user.enabled) == ("hash-1", "hash-2", 0)


def test_the_user_of_an_agent_the_file_no_longer_lists_is_turned_off_and_no_other(site):
	dropped = site.add_user("hub-ai-old-agent@erp.invalid", ["Hub AI old-agent"])
	kept = site.add_user(MAIL, [MAIL_ROLE])
	api_user = site.add_user("hub-api@erp.invalid", ["Hub User Manager"])
	person = site.add_user("jane@example.com", ["Sales User"])

	turned_off = agent_users.turn_off_dropped_agents({"mail-drafter": None})

	assert turned_off == ["hub-ai-old-agent@erp.invalid"]
	assert dropped.enabled == 0
	assert (kept.enabled, api_user.enabled, person.enabled) == (1, 1, 1)

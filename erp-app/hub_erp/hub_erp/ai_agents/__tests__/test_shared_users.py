# License: MIT
"""The two shared users the AI tools used before each agent had its own are turned off, keys and all left as they are."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ai_agents import shared_users

AGENT = "hub-agent@erp.invalid"
READER = "hub-ai@erp.invalid"


class Site:
	def __init__(self):
		self.users = {}

	def add_user(self, name, enabled=1):
		user = SimpleNamespace(name=name, enabled=enabled, api_key=f"{name}-key", saved=0)
		user.save = lambda: setattr(user, "saved", user.saved + 1)
		self.users[name] = user
		return user

	def get_value(self, doctype, name, field):
		return self.users[name].enabled if name in self.users else None


@pytest.fixture
def site():
	site = Site()
	with mock.patch.object(shared_users, "frappe") as frappe:
		frappe.db.get_value.side_effect = site.get_value
		frappe.get_doc.side_effect = lambda doctype, name: site.users[name]
		yield site


def test_both_shared_users_are_turned_off_and_keep_their_keys(site):
	agent = site.add_user(AGENT)
	reader = site.add_user(READER)

	assert shared_users.turn_off_shared_users() == [AGENT, READER]

	assert (agent.enabled, agent.saved, agent.api_key) == (0, 1, f"{AGENT}-key")
	assert (reader.enabled, reader.saved, reader.api_key) == (0, 1, f"{READER}-key")


def test_a_shared_user_that_is_off_already_or_was_never_made_is_left_alone(site):
	reader = site.add_user(READER, enabled=0)

	assert shared_users.turn_off_shared_users() == []

	assert (reader.enabled, reader.saved) == (0, 0)


def test_an_agents_own_user_is_not_a_shared_user(site):
	own = site.add_user("hub-ai-mail-drafter@erp.invalid")

	shared_users.turn_off_shared_users()

	assert (own.enabled, own.saved) == (1, 0)

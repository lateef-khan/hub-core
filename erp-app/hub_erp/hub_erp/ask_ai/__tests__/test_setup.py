# License: MIT
"""The "Ask AI" step of site setup: the site's Agno address and Ask AI agent come from the setup script, or are taken
away, so the chat says "Not connected yet" (docs/erp-app/ask-ai/agno.md)."""

from hub_erp.ask_ai import setup


class Config(dict):
	"""site_config.json as the framework's `update_site_config` keeps it: the value "None" takes the key away."""

	def update(self, key, value):
		if value == "None":
			self.pop(key, None)
		else:
			self[key] = value


def test_the_stacks_agno_and_the_companys_agent_connect_the_site(monkeypatch):
	config = Config()
	monkeypatch.setattr(setup, "update_site_config", config.update)

	line = setup.apply_ask_ai({"AGNO_URL": "http://agno:7777", "ASK_AI_AGENT": "helper"})

	assert config == {"hub_agno_url": "http://agno:7777", "hub_ask_ai_agent": "helper"}
	assert line == "Ask AI: the agent helper at http://agno:7777."


def test_a_stack_without_agno_or_without_an_ask_ai_agent_leaves_the_site_not_connected(monkeypatch):
	for environ in ({"AGNO_URL": "http://agno:7777", "ASK_AI_AGENT": ""}, {"ASK_AI_AGENT": "helper"}, {}):
		config = Config(hub_agno_url="http://agno:7777", hub_ask_ai_agent="helper")
		monkeypatch.setattr(setup, "update_site_config", config.update)

		line = setup.apply_ask_ai(environ)

		assert config == {}
		assert line == "Ask AI: not connected (no Agno app, or no ASK_AI agent in agno/agents/)."

"""The "Agno" step of site setup: the site's Agno address comes from the setup script and the agent Ask AI offers first
is the entry of `hub_erp_agents` with chat, or both are taken away, so the chat says "Not connected yet"
(docs/erp-app/ask-ai/agno.md). The Hub program's public key is kept beside them when the stack has one
(docs/erp-app/ai-agent-rights/run-note.md)."""

import pytest

from hub_erp.ai_agents.types.agent_entry import AgentEntry
from hub_erp.ai_agents.types.listed_agent import ListedAgent
from hub_erp.ask_ai import setup

MAIL_DRAFTER = ListedAgent(
	"acme_custom", AgentEntry(name="mail-drafter", module="acme_custom.agents.mail_drafter", kind="workflow")
)
HELPER = ListedAgent(
	"acme_custom", AgentEntry(name="helper", module="acme_custom.agents.helper", kind="agent", chat=True)
)


class Config(dict):
	"""site_config.json as the framework's `update_site_config` keeps it: the value "None" takes the key away."""

	def update(self, key, value):
		if value == "None":
			self.pop(key, None)
		else:
			self[key] = value


@pytest.fixture
def config(monkeypatch):
	config = Config(hub_agno_url="http://old:7777", hub_ask_ai_agent="old")
	monkeypatch.setattr(setup, "update_site_config", config.update)
	return config


def test_the_stacks_agno_connects_the_jobs_and_the_chat_which_offers_the_chat_entry_first(config):
	line = setup.apply_ask_ai({"AGNO_URL": "http://agno:7777"}, [MAIL_DRAFTER, HELPER])

	assert config == {"hub_agno_url": "http://agno:7777", "hub_ask_ai_agent": "helper"}
	assert line == "Agno: agent runs and Ask AI call http://agno:7777. Ask AI offers the agent helper first."


def test_a_stack_with_agno_and_no_chat_entry_still_connects_the_jobs_and_the_chat(config):
	line = setup.apply_ask_ai({"AGNO_URL": "http://agno:7777"}, [MAIL_DRAFTER])

	assert config == {"hub_agno_url": "http://agno:7777"}
	assert line == "Agno: agent runs and Ask AI call http://agno:7777."


def test_a_stack_without_agno_connects_nothing(config):
	line = setup.apply_ask_ai({}, [HELPER])

	assert config == {}
	assert line == "Agno: not connected (no agno app in the stack)."


def test_the_hub_programs_key_is_kept_so_the_agents_tool_calls_take_its_note(config):
	line = setup.apply_ask_ai(
		{"AGNO_URL": "http://agno:7777", "AGNO_PROGRAM_JWT_VERIFICATION_KEY": "ssh-ed25519 AAAA-program"},
		[MAIL_DRAFTER],
	)

	assert config == {"hub_agno_url": "http://agno:7777", "hub_agno_program_key": "ssh-ed25519 AAAA-program"}
	assert (
		line
		== "Agno: agent runs and Ask AI call http://agno:7777. The agents' tool calls take the Hub program's run note."
	)

"""What AI Settings must hold when it is saved (docs/erp-app/ai-settings.md)."""

from hub_erp.ai_settings.settings_check import problems
from hub_erp.ai_settings.types.server_row import ServerRow


def row(address="https://api.openai.com/v1", model="gpt-5", index=1):
	return ServerRow(index=index, address=address, model=model)


def test_servers_with_a_web_address_and_a_model_have_no_problem():
	assert problems([row(), row("http://ollama:11434/v1", "llama3", 2)]) == []


def test_no_server_has_no_problem():
	assert problems([]) == []


def test_an_address_that_is_not_a_web_address_is_refused():
	assert problems([row("api.openai.com/v1", index=2)]) == [
		"Row 2: the address must start with https:// or http://, such as https://api.openai.com/v1."
	]


def test_a_row_with_no_model_is_refused():
	assert problems([row(model=" ", index=3)]) == ["Row 3: name the model to ask at this server."]

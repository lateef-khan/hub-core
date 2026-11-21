# License: MIT
"""The agent client against a fake Open WebUI v0.13.3 (fake_open_webui.py). The protocol is the one a lab against the
real image proved: only a saved chat, a streamed request and the tool ids it names make Open WebUI run the agent's
tools, and a `session_id` would add Open WebUI's own built-in tools."""

import time

import pytest

from hub_erp.external_api.open_webui.__tests__.fake_open_webui import (
	ANSWER,
	MODEL,
	TOKEN,
	TOOL_IDS,
	FakeOpenWebUi,
)
from hub_erp.external_api.open_webui.agent import OpenWebUiAgent
from hub_erp.external_api.open_webui.types.open_webui_error import OpenWebUiError
from hub_erp.external_api.types.external_api_error import ExternalApiError


@pytest.fixture
def owui():
	fake = FakeOpenWebUi()
	yield fake
	fake.close()


def test_the_answer_is_the_last_message_item_with_the_tools_the_model_called(owui):
	reply = OpenWebUiAgent(owui.url, TOKEN, MODEL).ask("Where is order 1001?")

	assert reply.text == ANSWER
	assert reply.tools == ["order_status"]


def test_the_completion_is_streamed_on_the_saved_chat_with_the_agents_tools_and_no_session(owui):
	OpenWebUiAgent(owui.url, TOKEN, MODEL).ask("Where is order 1001?")

	[body] = owui.completions
	assert body["stream"] is True
	assert body["model"] == MODEL
	assert body["tool_ids"] == TOOL_IDS
	assert body["chat_id"] == "chat-1"
	assert body["id"] == body["user_message"]["childrenIds"][0]
	assert "session_id" not in body
	assert "response_format" not in body
	assert body["messages"] == [{"role": "user", "content": "Where is order 1001?"}]


def test_a_response_format_goes_with_the_question_as_given(owui):
	answer_format = {"type": "json_schema", "json_schema": {"name": "answer", "schema": {"type": "object"}}}

	OpenWebUiAgent(owui.url, TOKEN, MODEL).ask("one", response_format=answer_format)

	assert owui.completions[0]["response_format"] == answer_format


def test_the_tool_ids_are_read_once_per_client(owui):
	agent = OpenWebUiAgent(owui.url, TOKEN, MODEL)

	agent.ask("one")
	agent.ask("two")

	assert owui.requests.count(("GET", "/api/v1/models/model")) == 1


def test_the_chat_is_deleted_after_an_answer(owui):
	OpenWebUiAgent(owui.url, TOKEN, MODEL).ask("one")

	assert owui.chats == {}


@pytest.mark.parametrize(
	("saved", "error"),
	[
		({"error": {"content": "429: rate limited"}}, "the agent answered with an error: 429: rate limited"),
		({"content": "", "output": []}, "the agent's answer is empty"),
	],
)
def test_an_error_or_an_empty_answer_is_refused_and_the_chat_still_deleted(owui, saved, error):
	owui.saved = saved

	with pytest.raises(OpenWebUiError) as refused:
		OpenWebUiAgent(owui.url, TOKEN, MODEL).ask("one")

	assert str(refused.value) == error
	assert owui.chats == {}


def test_no_answer_in_time_is_refused_and_the_chat_still_deleted(owui):
	owui.answer_delay = 1.5

	with pytest.raises(OpenWebUiError, match="no answer from Open WebUI in 1 s"):
		OpenWebUiAgent(owui.url, TOKEN, MODEL, answer_seconds=1).ask("one")

	assert owui.chats == {}


def test_a_stream_that_runs_past_the_limit_is_refused_and_the_chat_still_deleted(owui):
	owui.stream_gaps = [0.2] * 15

	started = time.monotonic()
	with pytest.raises(OpenWebUiError, match="no answer from Open WebUI in 1 s"):
		OpenWebUiAgent(owui.url, TOKEN, MODEL, answer_seconds=1).ask("one")

	assert time.monotonic() - started < 2.5
	assert owui.chats == {}


def test_a_quiet_stream_is_cut_at_the_limit_not_at_its_next_chunk(owui):
	owui.stream_gaps = [0.0, 1.5, 1.9]

	started = time.monotonic()
	with pytest.raises(OpenWebUiError, match="no answer from Open WebUI in 2 s"):
		OpenWebUiAgent(owui.url, TOKEN, MODEL, answer_seconds=2).ask("one")

	assert time.monotonic() - started < 2.8
	assert owui.chats == {}


def test_a_wrong_token_is_refused_with_the_shared_error(owui):
	with pytest.raises(ExternalApiError, match="HTTP 401"):
		OpenWebUiAgent(owui.url, "wrong", MODEL).ask("one")

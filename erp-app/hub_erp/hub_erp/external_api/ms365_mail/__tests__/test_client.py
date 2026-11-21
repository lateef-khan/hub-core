# License: MIT
"""The mail client against a fake of Hub Core's mail server's HTTP edge (fake_mail_server.py): MCP over Streamable
HTTP, the key in `X-Api-Key`, the mailbox in `userId`. The error text is the server's own for Microsoft Graph's 404."""

import json

import pytest
from pydantic import BaseModel

from hub_erp.external_api.ms365_mail.__tests__.fake_mail_server import KEY, FakeMailServer
from hub_erp.external_api.ms365_mail.client import Ms365MailClient
from hub_erp.external_api.ms365_mail.types.ms365_mail_error import Ms365MailError
from hub_erp.external_api.types.external_api_error import ExternalApiError

MAILBOX = "service@example.com"
NOT_FOUND = '{"error": "Microsoft Graph API error: 404 Not Found - ErrorItemNotFound"}'


class Labels(BaseModel):
	id: str
	categories: list[str]


@pytest.fixture
def server(request):
	"""The fake server. It answers in plain JSON, or in server-sent events when a test asks with `sse`."""
	fake = FakeMailServer(sse=getattr(request, "param", False))
	fake.answers["get-shared-mailbox-message"] = (
		json.dumps({"id": "A", "categories": ["Red category"]}),
		False,
	)
	yield fake
	fake.close()


@pytest.mark.parametrize("server", [False, True], ids=["plain JSON", "event stream"], indirect=True)
def test_a_call_opens_a_session_names_the_mailbox_and_gives_back_the_answer_in_the_callers_shape(server):
	with Ms365MailClient(server.url, KEY, MAILBOX) as mail:
		answer = mail.call("get-shared-mailbox-message", {"messageId": "A", "select": "categories"}, Labels)

	assert answer == Labels(id="A", categories=["Red category"])
	assert server.methods == ["initialize", "notifications/initialized", "tools/call"]
	assert server.calls == [
		("get-shared-mailbox-message", {"userId": MAILBOX, "messageId": "A", "select": "categories"})
	]


def test_the_session_is_closed_at_the_end(server):
	with Ms365MailClient(server.url, KEY, MAILBOX) as mail:
		mail.call("get-shared-mailbox-message", {"messageId": "A"}, Labels)
		assert server.sessions_open == {"session-1"}

	assert server.sessions_open == set()


def test_a_session_whose_handshake_fails_after_it_opened_is_closed(server):
	server.failing.add("notifications/initialized")

	with pytest.raises(Ms365MailError, match="HTTP 500"), Ms365MailClient(server.url, KEY, MAILBOX):
		pass

	assert server.sessions_open == set()


def test_a_tool_the_server_refuses_raises_with_graphs_text(server):
	server.answers["move-shared-mailbox-message"] = (NOT_FOUND, True)

	with Ms365MailClient(server.url, KEY, MAILBOX) as mail, pytest.raises(Ms365MailError) as refused:
		mail.call(
			"move-shared-mailbox-message", {"messageId": "gone", "body": {"DestinationId": "f"}}, Labels
		)

	assert "404 Not Found - ErrorItemNotFound" in str(refused.value)


def test_a_tool_the_server_does_not_have_raises_with_the_servers_message(server):
	with Ms365MailClient(server.url, KEY, MAILBOX) as mail, pytest.raises(Ms365MailError) as refused:
		mail.call("send-mail", {}, Labels)

	assert str(refused.value) == "send-mail: Tool send-mail not found"


def test_an_answer_not_of_the_callers_shape_is_refused(server):
	server.answers["get-shared-mailbox-message"] = (json.dumps({"id": "A"}), False)

	with Ms365MailClient(server.url, KEY, MAILBOX) as mail, pytest.raises(Ms365MailError) as refused:
		mail.call("get-shared-mailbox-message", {"messageId": "A"}, Labels)

	assert str(refused.value) == "get-shared-mailbox-message: the mail server's answer has an unknown shape"


def test_a_wrong_key_is_refused_before_any_tool_runs_with_the_shared_error(server):
	with pytest.raises(ExternalApiError, match="HTTP 401"), Ms365MailClient(server.url, "wrong", MAILBOX):
		pass

	assert server.calls == []


def test_a_server_that_does_not_answer_is_refused():
	closed = FakeMailServer()
	closed.close()

	with (
		pytest.raises(Ms365MailError, match="could not be reached"),
		Ms365MailClient(closed.url, KEY, MAILBOX, seconds=2),
	):
		pass

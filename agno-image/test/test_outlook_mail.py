"""hub_agno's Outlook mail tools (hub_agno/tools/outlook_mail.py): the agent's toolkit and the one-step mailbox, against a
fake of Hub Core's mail server (test/fake_mail_mcp.py). The tool names and arguments are the mail server's
(ms365-mail-image/README.md, "Choose the tools"); Graph's 404 text is the one the ERP's mail client tests use
(erp-app/hub_erp/hub_erp/external_api/ms365_mail/__tests__/test_client.py)."""

import asyncio
from collections.abc import Iterator

import pytest
from fake_mail_mcp import FakeMailServer

from hub_agno import (
	CallError,
	GraphItem,
	Mailbox,
	folder_id,
	get_categories,
	move_message,
	outlook_mail_tools,
	set_categories,
)

MAILBOX = "service@example.com"


@pytest.fixture
def mail_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeMailServer]:
	fake = FakeMailServer({"AAMk-1": {"categories": ["Customer"], "folder": "inbox"}})

	with fake.serve() as url:
		monkeypatch.setenv("MAIL_MCP_URL", url)
		monkeypatch.setenv("MS365_MAIL_API_KEY", "mail-key")
		yield fake


def in_mailbox(step):
	"""Run one step's mail calls on one Mailbox, and close it at the end, as a workflow step does."""

	async def run():
		mail = Mailbox(MAILBOX)

		try:
			return await step(mail)
		finally:
			await mail.aclose()

	return asyncio.run(run())


def test_the_agents_toolkit_offers_only_the_named_tools_with_the_mail_servers_key(
	mail_server: FakeMailServer,
) -> None:
	async def offered() -> list[str]:
		async with outlook_mail_tools(["list-shared-mailbox-folders", "get-shared-mailbox-message"]) as tools:
			return sorted(tools.functions)

	assert asyncio.run(offered()) == ["get-shared-mailbox-message", "list-shared-mailbox-folders"]
	assert set(mail_server.keys) == {"mail-key"}


def test_the_toolkit_reaches_the_stacks_mail_server_unless_the_setting_moves_it_and_reads_no_key_when_made(
	monkeypatch: pytest.MonkeyPatch,
) -> None:
	monkeypatch.delenv("MAIL_MCP_URL", raising=False)
	monkeypatch.delenv("MS365_MAIL_API_KEY", raising=False)

	assert outlook_mail_tools(["list-shared-mailbox-folders"]).url == "http://ms365-mail:8000/mcp"

	monkeypatch.setenv("MAIL_MCP_URL", "http://mail.example.test/mcp")

	assert outlook_mail_tools(["list-shared-mailbox-folders"]).url == "http://mail.example.test/mcp"


def test_a_step_makes_a_missing_folder_once_and_then_finds_it(mail_server: FakeMailServer) -> None:
	async def step(mail: Mailbox) -> tuple[str, str]:
		return await folder_id(mail, "Completed"), await folder_id(mail, "completed")

	assert in_mailbox(step) == ("folder-1", "folder-1")
	assert mail_server.folders == {"Completed": "folder-1"}
	assert set(mail_server.mailboxes) == {MAILBOX}
	assert set(mail_server.keys) == {"mail-key"}
	assert mail_server.sessions == 1


def test_a_folder_made_since_the_look_is_found_again(mail_server: FakeMailServer) -> None:
	mail_server.made_meanwhile.add("Completed")

	assert in_mailbox(lambda mail: folder_id(mail, "Completed")) == "folder-1"


def test_a_folder_name_with_a_quote_is_found(mail_server: FakeMailServer) -> None:
	mail_server.folders["Pat's"] = "folder-7"

	assert in_mailbox(lambda mail: folder_id(mail, "Pat's")) == "folder-7"


def test_a_step_reads_and_writes_an_emails_labels_and_moves_it(mail_server: FakeMailServer) -> None:
	async def step(mail: Mailbox) -> list[str]:
		await set_categories(mail, "AAMk-1", ["Customer", "AI Claimed"])
		labels = await get_categories(mail, "AAMk-1")
		await move_message(mail, "AAMk-1", "folder-1")
		return labels

	assert in_mailbox(step) == ["Customer", "AI Claimed"]
	assert mail_server.messages == {
		"MOVED-1": {"categories": ["Customer", "AI Claimed"], "folder": "folder-1"}
	}


def test_a_refused_call_raises_a_call_error_with_the_tool_and_graphs_text(
	mail_server: FakeMailServer,
) -> None:
	with pytest.raises(CallError, match="get-shared-mailbox-message: .*404 Not Found - ErrorItemNotFound"):
		in_mailbox(lambda mail: get_categories(mail, "AAMk-gone"))


def test_an_answer_of_another_shape_raises_a_call_error(mail_server: FakeMailServer) -> None:
	with pytest.raises(
		CallError, match="list-shared-mailbox-folders: the mail server's answer has an unknown shape"
	):
		in_mailbox(
			lambda mail: mail.call(
				"list-shared-mailbox-folders", {"filter": "displayName eq 'Inbox'"}, GraphItem
			)
		)


def test_a_missing_key_raises_a_call_error_that_names_the_setting_and_calls_nothing(
	mail_server: FakeMailServer, monkeypatch: pytest.MonkeyPatch
) -> None:
	monkeypatch.delenv("MS365_MAIL_API_KEY")

	with pytest.raises(CallError, match="MS365_MAIL_API_KEY is not set"):
		in_mailbox(lambda mail: folder_id(mail, "Completed"))

	assert mail_server.keys == []


def test_a_mail_server_that_does_not_answer_raises_a_call_error(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setenv("MAIL_MCP_URL", "http://127.0.0.1:9/mcp")
	monkeypatch.setenv("MS365_MAIL_API_KEY", "mail-key")

	with pytest.raises(CallError, match="the mail server could not be reached"):
		in_mailbox(lambda mail: folder_id(mail, "Completed"))

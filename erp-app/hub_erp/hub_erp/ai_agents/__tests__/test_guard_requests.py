# License: MIT
"""Guard G1: an agent's key reads through ERPNext's MCP endpoint and nothing else."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ai_agents import guard

AGENT = "hub-ai-mail-drafter@erp.invalid"
# Frappe 16.54's MCP tools with the annotations Frappe gives them (frappe/mcp/tools/discover.py, documents.py,
# methods.py).
FRAPPE_TOOLS = (
	SimpleNamespace(name="search_doctypes", annotations={"readOnlyHint": True}),
	SimpleNamespace(name="list_documents", annotations={"readOnlyHint": True}),
	SimpleNamespace(name="get_document", annotations={"readOnlyHint": True}),
	SimpleNamespace(name="count_documents", annotations={"readOnlyHint": True}),
	SimpleNamespace(name="create_document", annotations={"destructiveHint": False}),
	SimpleNamespace(name="update_document", annotations={"destructiveHint": True}),
	SimpleNamespace(name="delete_document", annotations={"destructiveHint": True}),
	SimpleNamespace(name="call_method", annotations={"destructiveHint": True}),
	SimpleNamespace(name="call_document_method", annotations={"destructiveHint": True}),
)


@pytest.fixture
def request_as():
	"""Signs `user` in and sends one request; returns the mocked frappe, whose `throw` is the refusal."""
	with (
		mock.patch.object(guard, "frappe") as frappe,
		mock.patch.object(guard, "registry", return_value=FRAPPE_TOOLS),
	):

		def send(user, method="POST", path="/api/v2/mcp", body=None):
			frappe.session.user = user
			frappe.request.method = method
			frappe.request.path = path
			frappe.request.get_json.return_value = body
			guard.refuse_outside_mcp_reads()
			return frappe

		yield send


def _call(tool):
	return {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": {}}}


@pytest.mark.parametrize("tool", ["get_document", "list_documents", "count_documents", "search_doctypes"])
def test_an_agent_may_call_a_tool_frappe_marks_read_only(request_as, tool):
	assert not request_as(AGENT, body=_call(tool)).throw.called


@pytest.mark.parametrize(
	"tool",
	[
		"call_method",
		"call_document_method",
		"create_document",
		"update_document",
		"delete_document",
		"no_such_tool",
	],
)
def test_an_agent_may_not_call_a_tool_frappe_does_not_mark_read_only(request_as, tool):
	frappe = request_as(AGENT, body=_call(tool))

	frappe.throw.assert_called_once()
	assert frappe.throw.call_args.args[1] is frappe.PermissionError


@pytest.mark.parametrize("method", ["initialize", "tools/list", "ping", "server/discover"])
def test_an_agent_may_open_the_session_and_list_the_tools(request_as, method):
	body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": {}}

	assert not request_as(AGENT, body=body).throw.called


@pytest.mark.parametrize(
	("method", "path"),
	[
		("GET", "/api/v2/document/Customer"),
		("GET", "/api/resource/Customer"),
		("POST", "/api/method/frappe.client.get_list"),
		("GET", "/app/customer"),
		("GET", "/api/v2/mcp"),
	],
)
def test_an_agent_key_does_nothing_but_post_to_the_mcp_endpoint(request_as, method, path):
	assert request_as(AGENT, method=method, path=path, body=_call("get_document")).throw.called


def test_the_endpoint_with_a_trailing_slash_is_the_same_endpoint(request_as):
	assert not request_as(AGENT, path="/api/v2/mcp/", body=_call("get_document")).throw.called


@pytest.mark.parametrize("body", [None, [_call("get_document")], {"method": "tools/call", "params": "x"}])
def test_a_body_the_guard_cannot_read_as_one_request_is_refused(request_as, body):
	assert request_as(AGENT, body=body).throw.called


@pytest.mark.parametrize("user", ["Guest", "Administrator", "jane@example.com", "hub-ai@erp.invalid"])
def test_any_other_user_is_left_to_frappes_own_rules(request_as, user):
	assert not request_as(user, method="GET", path="/api/v2/document/Customer", body=None).throw.called

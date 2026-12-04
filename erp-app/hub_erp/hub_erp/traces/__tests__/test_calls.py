# License: MIT

from types import SimpleNamespace

import pytest

from hub_erp.traces import calls


@pytest.fixture
def monitor(monkeypatch):
	"""A stand-in for the framework's monitor of one request: `line` is the data its `stop` dumps."""
	line = {}
	monkeypatch.setattr(calls, "add_data_to_monitor", lambda **data: line.update(data))
	return line


def _request(monkeypatch, path="/api/method/acme_custom.api.orders", authorization=None, sid=None):
	headers = {"Authorization": authorization} if authorization is not None else {}
	cookies = {"sid": sid} if sid is not None else {}
	monkeypatch.setattr(
		calls, "frappe", SimpleNamespace(request=SimpleNamespace(path=path, headers=headers, cookies=cookies))
	)


@pytest.mark.parametrize(
	("authorization", "sid", "kind"),
	[
		("token 1a2b3c:4d5e6f", None, "token"),
		("Bearer kJ8tq1", None, "bearer"),
		("Basic MWEyYjNjOjRkNWU2Zg==", "Guest", "basic"),
		(None, "6f1c2d3e4a5b", "session"),
		(None, "Guest", "guest"),
		(None, None, "guest"),
		# Not a scheme the framework signs in with: the cookie decides.
		("Negotiate YIIC", "6f1c2d3e4a5b", "session"),
	],
)
def test_the_sign_in_kind_of_an_api_call_comes_from_the_header_scheme_and_the_sid_cookie(
	monitor, monkeypatch, authorization, sid, kind
):
	_request(monkeypatch, authorization=authorization, sid=sid)

	calls.note_auth()

	assert monitor == {"hub_core_auth": kind}


def test_a_request_off_an_api_method_path_gets_nothing(monitor, monkeypatch):
	_request(monkeypatch, path="/app/sales-order", authorization="token 1a2b3c:4d5e6f")

	calls.note_auth()

	assert monitor == {}


def test_a_broken_request_never_raises_into_the_request(monitor, monkeypatch):
	monkeypatch.setattr(calls, "frappe", SimpleNamespace())

	calls.note_auth()

	assert monitor == {}

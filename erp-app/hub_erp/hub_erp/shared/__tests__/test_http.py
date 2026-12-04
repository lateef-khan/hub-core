# License: MIT
"""The shared outbound HTTP session (`shared/http.py`), against a real HTTP server on this machine. The expected counts
and waits come from urllib3's `Retry` contract (https://urllib3.readthedocs.io/en/stable/reference/urllib3.util.html):
`status=n` allows n retries, so n + 1 calls; the backoff before retry k (k > 1) is `backoff_factor * 2 ** (k - 1)`, and
none before the first; `allowed_methods` leaves POST out by default; with `raise_on_status=False` the last answer is
given back when the retries run out."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hub_erp.shared import http as module
from hub_erp.shared.http import HttpSession


class Unreached(Exception):
	pass


class Server:
	"""Answers each call with the next status of `answers` (the last one again when they run out), after `delay` seconds,
	and counts the calls."""

	def __init__(self):
		self.answers = [200]
		self.headers = {}
		self.delay = 0.0
		self.calls = 0
		server = self

		class Handler(BaseHTTPRequestHandler):
			def _answer(self):
				server.calls += 1
				status = server.answers[min(server.calls, len(server.answers)) - 1]
				time.sleep(server.delay)
				self.send_response(status)
				for name, value in server.headers.items():
					self.send_header(name, value)
				self.send_header("Content-Length", "2")
				self.end_headers()
				self.wfile.write(b"{}")

			do_GET = do_POST = _answer

			def log_message(self, *_args):
				pass

		self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.url = f"http://127.0.0.1:{self.http.server_port}/"


@pytest.fixture
def server():
	found = Server()
	thread = threading.Thread(target=found.http.serve_forever, daemon=True)
	thread.start()
	yield found
	found.http.shutdown()
	found.http.server_close()


def session(**options):
	return HttpSession(lambda error: Unreached(type(error).__name__), **options)


@pytest.mark.parametrize("status", [429, 502, 503, 504])
def test_a_get_answered_with_a_passing_failure_is_asked_again(server, status):
	server.answers = [status, 200]

	with session() as http:
		response = http.get(server.url)

	assert (response.status_code, server.calls) == (200, 2)


def test_a_get_that_keeps_failing_is_asked_three_times_and_gives_back_the_last_answer(server):
	server.answers = [503]

	with session() as http:
		response = http.get(server.url)

	assert (response.status_code, server.calls) == (503, 3)


def test_the_second_retry_waits_the_backoff_and_the_first_does_not(server):
	# Two retries: no wait before the first, BACKOFF_SECONDS * 2 ** 1 = 1 s before the second.
	server.answers = [503, 503, 200]

	with session() as http:
		started = time.monotonic()
		http.get(server.url)
		waited = time.monotonic() - started

	assert 1.0 <= waited < 2.0


@pytest.mark.parametrize("status", [500, 404, 401])
def test_a_failure_that_does_not_pass_is_not_asked_again(server, status):
	server.answers = [status, 200]

	with session() as http:
		response = http.get(server.url)

	assert (response.status_code, server.calls) == (status, 1)


def test_a_post_is_not_asked_again(server):
	server.answers = [503, 200]

	with session() as http:
		response = http.post(server.url, json={})

	assert (response.status_code, server.calls) == (503, 1)


def test_a_post_the_caller_says_is_safe_to_repeat_is_asked_again(server):
	server.answers = [503, 200]

	with session(retry_post=True) as http:
		response = http.post(server.url, json={})

	assert (response.status_code, server.calls) == (200, 2)


def test_no_retries_asks_once(server):
	server.answers = [503, 200]

	with session(retries=0, retry_post=True) as http:
		response = http.post(server.url, json={})

	assert (response.status_code, server.calls) == (503, 1)


def test_a_retry_after_header_is_obeyed_only_up_to_the_cap(server, monkeypatch):
	monkeypatch.setattr(module, "RETRY_AFTER_MAX_SECONDS", 0.2)
	server.answers = [429, 200]
	server.headers = {"Retry-After": "30"}

	with session() as http:
		started = time.monotonic()
		response = http.get(server.url)
		waited = time.monotonic() - started

	assert response.status_code == 200
	assert 0.2 <= waited < 2.0


def test_a_call_with_no_answer_in_the_default_time_is_the_callers_error_and_is_not_asked_again(server):
	server.delay = 0.5

	with session(timeout=0.1) as http, pytest.raises(Unreached, match="ReadTimeout") as raised:
		http.get(server.url)

	assert raised.value.__cause__ is None
	assert raised.value.__suppress_context__
	time.sleep(0.6)
	assert server.calls == 1


def test_a_timeout_the_call_names_wins_over_the_default(server):
	server.delay = 0.3

	with session(timeout=0.1) as http:
		response = http.get(server.url, timeout=2)

	assert response.status_code == 200


def test_a_server_that_is_not_there_is_the_callers_error():
	with session() as http, pytest.raises(Unreached, match="ConnectionError"):
		http.get("http://127.0.0.1:9/")

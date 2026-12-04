# License: MIT
"""Outbound HTTP from the ERP app: the one session every call to an outside service goes through.

    with HttpSession(lambda error: MyServiceError(f"no answer ({type(error).__name__})")) as http:
        response = http.get(url, params=params)

An `HttpSession` is a `requests.Session` that adds three things:

- a timeout on every call that names none (`timeout`, TIMEOUT_SECONDS unless the caller gives one);
- a retry, with exponential backoff, of an answer of 429, 502, 503 or 504 (`RETRY_STATUSES`), for the idempotent
  methods only (GET, HEAD, OPTIONS, PUT, DELETE, TRACE); a POST is retried only when the caller says it is safe to repeat
  (`retry_post=True`). urllib3's `Retry` does the retry: the first retry goes at once, the next waits `BACKOFF_SECONDS`
  times 2, then 4, and a `Retry-After` header is obeyed up to RETRY_AFTER_MAX_SECONDS. When the retries run out, the
  last answer is given back, so the caller reads its status as before. A lost connection and a timeout are not retried;
  `retries=0` turns every retry off, for a call that must run at most once;
- the one wrapper of a call that gets no answer: a `requests.RequestException` (a timeout, no connection) becomes the
  caller's own error, `fail(error)`, raised with no chained cause, because the cause's text can hold the URL and the URL
  can hold a key.

It is public: another app on the bench imports it as `from hub_erp.shared.http import HttpSession`. Caching stays with
each feature (`frappe.cache`); there is no HTTP cache here.
"""

from collections.abc import Callable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

TIMEOUT_SECONDS = 30
RETRIES = 2
BACKOFF_SECONDS = 0.5
RETRY_AFTER_MAX_SECONDS = 10
RETRY_STATUSES = frozenset({429, 502, 503, 504})


class _Retry(Retry):
	"""urllib3's Retry, with a `Retry-After` wait cut to RETRY_AFTER_MAX_SECONDS: a desk call must not wait an hour."""

	def parse_retry_after(self, retry_after: str) -> float:
		return min(super().parse_retry_after(retry_after), RETRY_AFTER_MAX_SECONDS)


class HttpSession(requests.Session):
	def __init__(
		self,
		fail: Callable[[requests.RequestException], Exception],
		*,
		timeout: float = TIMEOUT_SECONDS,
		retries: int = RETRIES,
		retry_post: bool = False,
	):
		super().__init__()
		self.fail = fail
		self.timeout = timeout

		methods = Retry.DEFAULT_ALLOWED_METHODS | {"POST"} if retry_post else Retry.DEFAULT_ALLOWED_METHODS
		retry = _Retry(
			total=retries,
			connect=0,
			read=False,
			status=retries,
			other=0,
			redirect=None,
			allowed_methods=methods,
			status_forcelist=RETRY_STATUSES,
			backoff_factor=BACKOFF_SECONDS,
			raise_on_status=False,
		)
		adapter = HTTPAdapter(max_retries=retry)
		for prefix in self.adapters.copy():
			self.mount(prefix, adapter)

	def request(self, method, url, **kwargs) -> requests.Response:
		if kwargs.get("timeout") is None:
			kwargs["timeout"] = self.timeout

		try:
			return super().request(method, url, **kwargs)
		except requests.RequestException as error:
			raise self.fail(error) from None

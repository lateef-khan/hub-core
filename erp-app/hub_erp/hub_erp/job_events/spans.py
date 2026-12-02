# License: MIT
"""Records job work as OpenTelemetry spans, written to the bench's `logs/job-events/` (writer.py).

- `job_span(name, attributes)` wraps one work item. The span ends OK, or ERROR with `error.type` when the block raises.
  The exception's message is never recorded.
- Every background job run gets a span of its own with no change to the job: `start_job_run` (a `before_job` hook) starts
  it, and `end_job_run` (an `after_job` hook) ends it. A `job_span` inside the job is its child.

Spans are written at once, one line per span (`SimpleSpanProcessor`): a batch in memory drops spans in a burst and
loses them when a worker is killed. Nothing here raises into the job.
"""

import logging
import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import frappe
from frappe.utils import get_bench_path
from opentelemetry import context as otel_context
from opentelemetry import trace
from opentelemetry.sdk.resources import SERVICE_NAME, SERVICE_VERSION, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.semconv.attributes.code_attributes import CODE_FUNCTION_NAME
from opentelemetry.semconv.attributes.error_attributes import ERROR_TYPE
from opentelemetry.trace import Span, Status, StatusCode

import hub_erp
from hub_erp.job_events import privacy
from hub_erp.job_events.names import SITE
from hub_erp.job_events.writer import OtlpJsonFileExporter

SCOPE = "hub_erp.job_events"
DEFAULT_SERVICE_NAME = "hub-erp"
# Where the running job's span waits for `end_job_run`, on `frappe.local`.
RUNNING = "hub_erp_job_run_span"
# A job's dotted method name. Any other name (a lambda's, say) is recorded as `UNNAMED_JOB`.
METHOD = re.compile(r"[A-Za-z_][\w.]*")
UNNAMED_JOB = "unnamed job"

logger = logging.getLogger(__name__)

_tracers: dict[Path, trace.Tracer] = {}


class JobSpan:
	"""The span a `job_span` block gets. Its attributes pass the allow-list (privacy.py)."""

	def __init__(self, span: Span, name: str, allowed: dict[str, frozenset[str]]):
		self._span = span
		self._name = name
		self._allowed = allowed

	def set_attributes(self, attributes: dict[str, object]) -> None:
		try:
			self._span.set_attributes(privacy.clean(self._name, attributes, self._allowed))
		except Exception:
			logger.exception("A job span attribute could not be set")

	def set_attribute(self, key: str, value: object) -> None:
		self.set_attributes({key: value})


@contextmanager
def job_span(name: str, attributes: dict[str, object] | None = None) -> Iterator[JobSpan]:
	"""Records the block as one span named `name`, a name on the allow-list. The block's own errors pass through."""
	span, allowed, token = _start(name, attributes or {})

	try:
		yield JobSpan(span, name, allowed)
	except BaseException as error:
		_end(span, token, error)
		raise
	else:
		_end(span, token, None)


def start_job_run(method: str = "", *_args, **_rest) -> None:
	"""`before_job` hook: starts the span of the job run, a root span named by the job's method."""
	try:
		name = method if METHOD.fullmatch(method or "") and len(method) <= privacy.MAX_TEXT else UNNAMED_JOB
		attributes = privacy.clean(
			name, {CODE_FUNCTION_NAME: name, SITE: getattr(frappe.local, "site", None)}, privacy.allow_list()
		)
		# A root span: a run that the framework retries leaves its first try's span open, and that is no parent.
		span = _tracer().start_span(name, context=otel_context.Context(), attributes=attributes)
		token = otel_context.attach(trace.set_span_in_context(span))
		setattr(frappe.local, RUNNING, (span, token))
	except Exception:
		logger.exception("The job run span could not start")


def end_job_run(*_args, **_rest) -> None:
	"""`after_job` hook: ends the span of the job run, ERROR when the job raised. The framework calls it in a `finally`,
	so `sys.exc_info()` holds the job's error, if any."""
	running = getattr(frappe.local, RUNNING, None)
	if not running:
		return

	setattr(frappe.local, RUNNING, None)
	span, token = running
	_end(span, token, sys.exc_info()[1])


def _start(name: str, attributes: dict[str, object]) -> tuple[Span, dict[str, frozenset[str]], object | None]:
	try:
		allowed = privacy.allow_list()
		if not privacy.known_name(name, allowed):
			logger.warning(
				"Job span name %r is not on the allow-list; no span is recorded", name[: privacy.MAX_TEXT]
			)
			return trace.INVALID_SPAN, allowed, None

		span = _tracer().start_span(name, attributes=privacy.clean(name, attributes, allowed))
		return span, allowed, otel_context.attach(trace.set_span_in_context(span))
	except Exception:
		logger.exception("A job span could not start")
		return trace.INVALID_SPAN, {}, None


def _end(span: Span, token: object | None, error: BaseException | None) -> None:
	try:
		if error is None:
			span.set_status(Status(StatusCode.OK))
		else:
			span.set_attribute(ERROR_TYPE, error_type(error))
			span.set_status(Status(StatusCode.ERROR))

		if token is not None:
			otel_context.detach(token)

		span.end()
	except Exception:
		logger.exception("A job span could not end")


def error_type(error: BaseException) -> str:
	"""The error's class, fully qualified as OpenTelemetry's `error.type` asks: never its message."""
	cls = type(error)
	name = cls.__qualname__ if cls.__module__ == "builtins" else f"{cls.__module__}.{cls.__qualname__}"
	return name[: privacy.MAX_TEXT]


def folder() -> Path:
	"""The bench's `logs/job-events/`."""
	return Path(get_bench_path()) / "logs" / "job-events"


def _tracer() -> trace.Tracer:
	path = folder()
	if path not in _tracers:
		resource = Resource.create(
			{
				SERVICE_NAME: os.environ.get("OTEL_SERVICE_NAME") or DEFAULT_SERVICE_NAME,
				SERVICE_VERSION: hub_erp.__version__,
			}
		)
		provider = TracerProvider(resource=resource)
		provider.add_span_processor(SimpleSpanProcessor(OtlpJsonFileExporter(path)))
		_tracers[path] = provider.get_tracer(SCOPE, hub_erp.__version__)

	return _tracers[path]

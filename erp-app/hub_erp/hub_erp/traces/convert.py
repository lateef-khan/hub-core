# License: MIT
"""Turns the framework's monitor log into OpenTelemetry spans, as OTLP JSON (docs/erp-app/traces.md).

Used by the nightly job that ships the spans (ship.py) and by the page's live spans (live.py). Each background job line,
and each request line `calls.kept` keeps (an API call), becomes one `ExportTraceServiceRequest`: a root span for the job
run or the call, and a child span for each of its items. A job run is a CONSUMER span, a call a SERVER span with
OpenTelemetry's HTTP attributes. A line that is not a monitor line is skipped and logged, and a line seen twice is
written once.

The spans are plain dicts in the OTLP JSON encoding (hex ids, 64-bit integers as strings, enums as integers), so no
OpenTelemetry package is needed: the SDK makes spans for code that runs now, with new random ids, and these spans
are of runs and calls that already ended. The ids come from the line, so converting a line again gives the same spans.
A job run's trace id is its uuid. A caller may choose a request's uuid (the framework takes its `X-Frappe-Request-Id`
header), so a call's ids are a hash of its kind, uuid and time: a call can never take a job run's ids.
"""

import hashlib
import json
import logging
import os
import re
import uuid
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

from pydantic import ValidationError

import hub_erp
from hub_erp.traces import calls, privacy
from hub_erp.traces.names import (
	CODE_FUNCTION_NAME,
	ERROR_TYPE,
	HTTP_REQUEST_METHOD,
	HTTP_RESPONSE_BODY_SIZE,
	HTTP_RESPONSE_STATUS_CODE,
	HTTP_ROUTE,
	JOB_SCHEDULED,
	JOB_WAIT,
	REQUEST_AUTH,
	REQUEST_ID,
	SITE,
)
from hub_erp.traces.types.monitor_line import MonitorItem, MonitorLine

SCOPE = "hub_erp.traces"
DEFAULT_SERVICE_NAME = "hub-erp"
JOB = "job"
# A job's dotted method name. Any other name (a lambda's, say) is recorded as `UNNAMED_JOB`.
METHOD = re.compile(r"[A-Za-z_][\w.]*")
UNNAMED_JOB = "unnamed job"

# The request ids the framework takes from a caller (frappe/monitor.py, `TRACE_ID_PATTERN`).
REQUEST_ID_FORM = re.compile(r"[0-9a-fA-F-]{8,64}")
# The HTTP methods OpenTelemetry names; any other is `_OTHER`.
HTTP_METHODS = frozenset(
	{"CONNECT", "DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT", "QUERY", "TRACE"}
)
OTHER_METHOD = "_OTHER"
SERVER_ERROR = 500

# OTLP enums, as integers.
SPAN_KIND_INTERNAL = 1
SPAN_KIND_SERVER = 2
SPAN_KIND_CONSUMER = 5
STATUS_UNSET = 0
STATUS_OK = 1
STATUS_ERROR = 2

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

logger = logging.getLogger(__name__)


def convert(
	lines: Iterable[str], resource: dict[str, str] | None = None, listed: Iterable[str] | None = None
) -> Iterator[dict]:
	"""One OTLP JSON `ExportTraceServiceRequest` per background job line and kept request line of the monitor log.
	`listed` is the apps' recorded methods (`calls.recorded_methods`, read when not given)."""
	resource = resource if resource is not None else resource_attributes()
	listed = tuple(listed) if listed is not None else calls.recorded_methods()
	seen: set[str] = set()

	for number, line in enumerate(lines, start=1):
		if not line.strip():
			continue

		try:
			record = MonitorLine.model_validate(json.loads(line))
		except ValueError, ValidationError:
			logger.warning("Monitor log line %d is not a monitor line; it is skipped", number)
			continue

		if not kept(record, listed) or trace_id(record) in seen:
			continue

		seen.add(trace_id(record))
		yield line_request(record, resource)


def kept(record: MonitorLine, listed: Iterable[str]) -> bool:
	"""Whether a line becomes spans: a background job line, or a request line `calls.kept` keeps."""
	if record.transaction_type == JOB:
		return record.job is not None
	return calls.kept(record, listed)


def line_request(record: MonitorLine, resource: dict[str, str]) -> dict:
	"""The OTLP JSON `ExportTraceServiceRequest` of one kept line."""
	spans = _call_spans(record) if record.transaction_type == calls.REQUEST else _job_spans(record)
	return _request(resource, spans)


def trace_id(record: MonitorLine) -> str:
	"""The trace id of a kept line: one line, one trace. A job line written twice has the same one."""
	if record.transaction_type == calls.REQUEST:
		return hashlib.sha256(_seed(record).encode()).hexdigest()[:32]
	return _trace_id(record.uuid)


def resource_attributes() -> dict[str, str]:
	"""The resource, from OpenTelemetry's own environment variables: `OTEL_RESOURCE_ATTRIBUTES` (such as
	`service.namespace=<stack>`) and `OTEL_SERVICE_NAME` (`hub-erp` when not set)."""
	attributes = {}

	for pair in os.environ.get("OTEL_RESOURCE_ATTRIBUTES", "").split(","):
		key, _, value = pair.partition("=")
		if key.strip() and value.strip():
			attributes[unquote(key.strip())] = unquote(value.strip())

	attributes["service.name"] = os.environ.get("OTEL_SERVICE_NAME") or DEFAULT_SERVICE_NAME
	attributes["service.version"] = hub_erp.__version__
	return attributes


def _job_spans(record: MonitorLine) -> list[dict]:
	name = record.job.method if METHOD.fullmatch(record.job.method) else UNNAMED_JOB
	name = name if len(name) <= privacy.MAX_TEXT else UNNAMED_JOB

	attributes = {
		CODE_FUNCTION_NAME: name,
		SITE: privacy.clean_value(record.site),
		JOB_WAIT: record.job.wait,
		JOB_SCHEDULED: record.job.scheduled,
		ERROR_TYPE: privacy.clean_value(record.exception) if record.exception else None,
	}
	status = STATUS_ERROR if record.exception else STATUS_UNSET
	return _root_and_items(record, name, SPAN_KIND_CONSUMER, attributes, status)


def _call_spans(record: MonitorLine) -> list[dict]:
	"""An API call as OpenTelemetry's HTTP server span: named `{method} {route}`, an error only on a 5xx answer."""
	request = record.request
	method = request.method if request.method in HTTP_METHODS else OTHER_METHOD
	status_code = request.status_code or 0
	failed = status_code >= SERVER_ERROR or bool(record.exception)
	error_type = record.exception or (str(status_code) if failed else None)

	attributes = {
		CODE_FUNCTION_NAME: calls.method_name(request.path),
		HTTP_REQUEST_METHOD: method,
		HTTP_ROUTE: request.path,
		HTTP_RESPONSE_STATUS_CODE: request.status_code,
		HTTP_RESPONSE_BODY_SIZE: request.response_length,
		SITE: privacy.clean_value(record.site),
		REQUEST_AUTH: record.hub_core_auth if record.hub_core_auth in calls.AUTH_KINDS else None,
		REQUEST_ID: record.uuid if REQUEST_ID_FORM.fullmatch(record.uuid) else None,
		ERROR_TYPE: privacy.clean_value(error_type) if error_type else None,
	}
	name = f"{'HTTP' if method == OTHER_METHOD else method} {request.path}"
	return _root_and_items(
		record, name, SPAN_KIND_SERVER, attributes, STATUS_ERROR if failed else STATUS_UNSET
	)


def _root_and_items(
	record: MonitorLine, name: str, kind: int, attributes: dict[str, object], status: int
) -> list[dict]:
	trace = trace_id(record)
	seed = _seed(record)
	root_id = _span_id(seed, "run")
	start = _unix_nano(record.timestamp)
	end = start + record.duration * 1000

	root = _span(trace, root_id, None, name, kind, start, end, attributes, status)
	items = [
		_item(trace, root_id, _span_id(seed, str(number)), item, end)
		for number, item in enumerate(record.hub_core_items)
	]
	return [root, *items]


def _item(trace_id: str, parent_id: str, span_id: str, item: MonitorItem, run_end: int) -> dict:
	status = {"OK": STATUS_OK, "ERROR": STATUS_ERROR}.get(item.status, STATUS_UNSET)
	name = privacy.clean_value(item.name) or "unnamed item"
	return _span(
		trace_id,
		span_id,
		parent_id,
		name,
		SPAN_KIND_INTERNAL,
		item.start,
		item.end or run_end,
		item.attributes,
		status,
	)


def _span(
	trace_id: str,
	span_id: str,
	parent_id: str | None,
	name: str,
	kind: int,
	start: int,
	end: int,
	attributes: dict[str, object],
	status: int,
) -> dict:
	span = {"traceId": trace_id, "spanId": span_id}
	if parent_id:
		span["parentSpanId"] = parent_id

	span.update(
		{
			"name": name,
			"kind": kind,
			"startTimeUnixNano": str(start),
			"endTimeUnixNano": str(end),
			"attributes": _attributes(attributes),
			"status": {"code": status} if status else {},
		}
	)
	return span


def _request(resource: dict[str, str], spans: list[dict]) -> dict:
	return {
		"resourceSpans": [
			{
				"resource": {"attributes": _attributes(resource)},
				"scopeSpans": [{"scope": {"name": SCOPE, "version": hub_erp.__version__}, "spans": spans}],
			}
		]
	}


def _attributes(attributes: dict[str, object]) -> list[dict]:
	"""OTLP `KeyValue`s. A value that is not a text, a number or a yes/no, or that holds an email address, is left out."""
	encoded = []

	for key, value in attributes.items():
		cleaned = privacy.clean_value(value)
		if cleaned is not None:
			encoded.append({"key": key, "value": _any_value(cleaned)})

	return encoded


def _any_value(value: str | bool | float) -> dict:
	if isinstance(value, bool):
		return {"boolValue": value}
	if isinstance(value, int):
		return {"intValue": str(value)}
	if isinstance(value, float):
		return {"doubleValue": value}
	return {"stringValue": value}


def _trace_id(monitor_uuid: str) -> str:
	"""The monitor's uuid as a 16-byte trace id in hex. A uuid that is not one is hashed."""
	try:
		return uuid.UUID(monitor_uuid).hex
	except ValueError:
		return hashlib.sha256(monitor_uuid.encode()).hexdigest()[:32]


def _seed(record: MonitorLine) -> str:
	"""What a line's span ids come from: a job line's uuid, or a request line's kind, uuid and time."""
	if record.transaction_type == calls.REQUEST:
		return f"{calls.REQUEST}:{record.uuid}:{record.timestamp.isoformat()}"
	return record.uuid


def _span_id(seed: str, part: str) -> str:
	"""An 8-byte span id in hex, the same each time for the same line and part."""
	return hashlib.sha256(f"{seed}:{part}".encode()).hexdigest()[:16]


def _unix_nano(moment: datetime) -> int:
	return (moment - EPOCH) // timedelta(microseconds=1) * 1000

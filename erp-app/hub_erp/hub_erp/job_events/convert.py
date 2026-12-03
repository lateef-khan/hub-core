# License: MIT
"""Turns the framework's monitor log into OpenTelemetry spans, as OTLP JSON (docs/erp-app/job-events.md).

Used by the nightly job that ships the spans (ship.py). Each background job line becomes one
`ExportTraceServiceRequest`: a root span for the job run, and a child span for each of its items. Request lines are
skipped: they carry the visitor's IP address. A line that is not a monitor line is skipped and logged, and a job line
seen twice (the same uuid) is written once.

The spans are plain dicts in the OTLP JSON encoding (hex ids, 64-bit integers as strings, enums as integers), so no
OpenTelemetry package is needed: the SDK makes spans for code that runs now, with new random ids, and these spans
are of jobs that already ran. The ids come from the monitor line's uuid, so converting a line again gives the same
spans.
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
from hub_erp.job_events import privacy
from hub_erp.job_events.names import (
	CODE_FUNCTION_NAME,
	ERROR_TYPE,
	JOB_SCHEDULED,
	JOB_WAIT,
	SITE,
)
from hub_erp.job_events.types.monitor_line import MonitorItem, MonitorLine

SCOPE = "hub_erp.job_events"
DEFAULT_SERVICE_NAME = "hub-erp"
JOB = "job"
# A job's dotted method name. Any other name (a lambda's, say) is recorded as `UNNAMED_JOB`.
METHOD = re.compile(r"[A-Za-z_][\w.]*")
UNNAMED_JOB = "unnamed job"

# OTLP enums, as integers.
SPAN_KIND_INTERNAL = 1
STATUS_UNSET = 0
STATUS_OK = 1
STATUS_ERROR = 2

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

logger = logging.getLogger(__name__)


def convert(lines: Iterable[str], resource: dict[str, str] | None = None) -> Iterator[dict]:
	"""One OTLP JSON `ExportTraceServiceRequest` per background job line of the monitor log."""
	resource = resource if resource is not None else resource_attributes()
	seen: set[str] = set()

	for number, line in enumerate(lines, start=1):
		if not line.strip():
			continue

		try:
			record = MonitorLine.model_validate(json.loads(line))
		except ValueError, ValidationError:
			logger.warning("Monitor log line %d is not a monitor line; it is skipped", number)
			continue

		if record.transaction_type != JOB or record.job is None or record.uuid in seen:
			continue

		seen.add(record.uuid)
		yield job_request(record, resource)


def job_request(record: MonitorLine, resource: dict[str, str]) -> dict:
	"""The OTLP JSON `ExportTraceServiceRequest` of one job line."""
	return _request(resource, _spans(record))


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


def _spans(record: MonitorLine) -> list[dict]:
	trace_id = _trace_id(record.uuid)
	run_id = _span_id(record.uuid, "run")
	start = _unix_nano(record.timestamp)
	end = start + record.duration * 1000
	name = record.job.method if METHOD.fullmatch(record.job.method) else UNNAMED_JOB
	name = name if len(name) <= privacy.MAX_TEXT else UNNAMED_JOB

	attributes = {
		CODE_FUNCTION_NAME: name,
		SITE: privacy.clean_value(record.site),
		JOB_WAIT: record.job.wait,
		JOB_SCHEDULED: record.job.scheduled,
		ERROR_TYPE: privacy.clean_value(record.exception) if record.exception else None,
	}
	run = _span(
		trace_id,
		run_id,
		None,
		name,
		start,
		end,
		attributes,
		STATUS_ERROR if record.exception else STATUS_UNSET,
	)
	items = [
		_item(trace_id, run_id, _span_id(record.uuid, str(number)), item, end)
		for number, item in enumerate(record.hub_core_items)
	]
	return [run, *items]


def _item(trace_id: str, parent_id: str, span_id: str, item: MonitorItem, run_end: int) -> dict:
	status = {"OK": STATUS_OK, "ERROR": STATUS_ERROR}.get(item.status, STATUS_UNSET)
	name = privacy.clean_value(item.name) or "unnamed item"
	return _span(trace_id, span_id, parent_id, name, item.start, item.end or run_end, item.attributes, status)


def _span(
	trace_id: str,
	span_id: str,
	parent_id: str | None,
	name: str,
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
			"kind": SPAN_KIND_INTERNAL,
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


def _span_id(monitor_uuid: str, part: str) -> str:
	"""An 8-byte span id in hex, the same each time for the same line and part."""
	return hashlib.sha256(f"{monitor_uuid}:{part}".encode()).hexdigest()[:16]


def _unix_nano(moment: datetime) -> int:
	return (moment - EPOCH) // timedelta(microseconds=1) * 1000

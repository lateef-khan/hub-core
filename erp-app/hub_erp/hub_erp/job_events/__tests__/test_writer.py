# License: MIT

import json
import os
import socket
from datetime import UTC, datetime

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExportResult
from opentelemetry.trace import Status, StatusCode

from hub_erp.job_events.writer import OtlpJsonFileExporter

DAY = datetime(2026, 12, 2, 23, 59, tzinfo=UTC)


def _tracer(exporter):
	provider = TracerProvider(resource=Resource.create({"service.name": "hub-erp"}))
	provider.add_span_processor(SimpleSpanProcessor(exporter))
	return provider.get_tracer("test")


def _lines(path):
	return [json.loads(line) for line in path.read_text().splitlines()]


def test_a_span_is_one_otlp_json_line_in_the_process_file_of_its_day(tmp_path):
	exporter = OtlpJsonFileExporter(tmp_path, now=lambda: DAY)
	tracer = _tracer(exporter)

	with tracer.start_as_current_span("hub_erp.coverage.restamp_all") as parent:
		parent.set_attribute("code.function.name", "hub_erp.coverage.restamp_all")
		parent.set_attribute("hub_core.items", 7)
		with tracer.start_as_current_span("step"):
			pass
		parent.set_status(Status(StatusCode.ERROR))

	path = tmp_path / "2026-12-02" / f"{socket.gethostname()}-{os.getpid()}.otlp.jsonl"
	child, root = (line["resourceSpans"][0] for line in _lines(path))
	span = root["scopeSpans"][0]["spans"][0]

	assert {"key": "service.name", "value": {"stringValue": "hub-erp"}} in root["resource"]["attributes"]
	assert root["scopeSpans"][0]["scope"]["name"] == "test"
	assert span["name"] == "hub_erp.coverage.restamp_all"
	# OTLP JSON: ids in hex (16 and 8 bytes), enums as integers, 64-bit integers as strings.
	assert span["traceId"] == f"{parent.get_span_context().trace_id:032x}"
	assert span["spanId"] == f"{parent.get_span_context().span_id:016x}"
	assert child["scopeSpans"][0]["spans"][0]["parentSpanId"] == span["spanId"]
	assert span["kind"] == 1
	assert span["status"] == {"code": 2}
	assert {"key": "hub_core.items", "value": {"intValue": "7"}} in span["attributes"]
	assert int(span["endTimeUnixNano"]) >= int(span["startTimeUnixNano"]) > 0


def test_a_new_day_starts_a_new_file(tmp_path):
	days = iter([datetime(2026, 12, 2, 23, 59, tzinfo=UTC), datetime(2026, 12, 3, 0, 1, tzinfo=UTC)])
	tracer = _tracer(OtlpJsonFileExporter(tmp_path, now=lambda: next(days)))

	for _ in range(2):
		with tracer.start_as_current_span("job"):
			pass

	assert sorted(path.parent.name for path in tmp_path.glob("*/*.otlp.jsonl")) == [
		"2026-12-02",
		"2026-12-03",
	]


def test_a_full_file_takes_no_more_lines_and_stays_under_the_cap(tmp_path):
	exporter = OtlpJsonFileExporter(tmp_path, max_file_bytes=1000, now=lambda: DAY)
	tracer = _tracer(exporter)

	for _ in range(10):
		with tracer.start_as_current_span("job"):
			pass

	path = exporter.path()
	written = len(_lines(path))
	assert 0 < written < 10

	with tracer.start_as_current_span("job"):
		pass

	assert len(_lines(path)) == written
	assert path.stat().st_size <= 1000


def test_a_file_that_cannot_be_written_fails_the_export_without_raising(tmp_path):
	# A file where the day's folder should be: the folder cannot be made.
	(tmp_path / "2026-12-02").write_text("")
	exporter = OtlpJsonFileExporter(tmp_path, now=lambda: DAY)
	tracer = _tracer(exporter)

	with tracer.start_as_current_span("job") as span:
		pass

	assert exporter.export([span]) == SpanExportResult.FAILURE

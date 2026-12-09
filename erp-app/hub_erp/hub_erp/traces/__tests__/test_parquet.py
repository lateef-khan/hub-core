"""The day file of spans another system sent: OpenTelemetry's own data model, with nothing only Hub Core writes."""

from datetime import datetime

import duckdb

from hub_erp.traces.parquet import day_file

START = 1796202000000000000
TRACE = "0af7651916cd43dd8448eb211c80319c"


def _value(value):
	if isinstance(value, bool):
		return {"boolValue": value}
	if isinstance(value, int):
		return {"intValue": str(value)}
	if isinstance(value, float):
		return {"doubleValue": value}
	if isinstance(value, list):
		return {"arrayValue": {"values": [_value(one) for one in value]}}
	if isinstance(value, dict):
		return {"kvlistValue": {"values": _key_values(value)}}
	return {"stringValue": value}


def _key_values(values):
	return [{"key": key, "value": _value(value)} for key, value in values.items()]


def _request(*spans, service="order-worker", scope="io.opentelemetry.rabbitmq"):
	"""An OTLP JSON `ExportTraceServiceRequest`, as an OpenTelemetry SDK sends one."""
	return {
		"resourceSpans": [
			{
				"resource": {"attributes": _key_values({"service.name": service})},
				"scopeSpans": [{"scope": {"name": scope, "version": "2.10.0"}, "spans": list(spans)}],
			}
		]
	}


def _span(span_id, name, kind, parent=None, attributes=None, events=(), links=(), status=None, seconds=1):
	span = {
		"traceId": TRACE,
		"spanId": span_id,
		"name": name,
		"kind": kind,
		"startTimeUnixNano": str(START),
		"endTimeUnixNano": str(START + seconds * 1_000_000_000),
		"attributes": _key_values(attributes or {}),
		"events": list(events),
		"links": list(links),
		"status": status or {},
	}
	if parent is not None:
		span["parentSpanId"] = parent
	return span


def _rows(data, tmp_path, sql):
	file = tmp_path / "day.parquet"
	file.write_bytes(data)
	return duckdb.sql(sql.replace("FROM day", f"FROM '{file}'")).fetchall()


def test_a_span_whose_parent_is_in_another_system_keeps_its_parent_and_its_links(tmp_path):
	consumer = _span(
		"b7ad6b7169203331",
		"orders process",
		5,
		parent="00f067aa0ba902b7",
		links=[{"traceId": "4bf92f3577b34da6a3ce929d0e0e4736", "spanId": "00f067aa0ba902b7"}],
	)

	data = day_file([_request(consumer)])

	assert _rows(data, tmp_path, "SELECT parent_span_id, links, service_name, scope_name FROM day") == [
		(
			"00f067aa0ba902b7",
			[{"trace_id": "4bf92f3577b34da6a3ce929d0e0e4736", "span_id": "00f067aa0ba902b7"}],
			"order-worker",
			"io.opentelemetry.rabbitmq",
		)
	]


def test_a_root_sent_with_an_empty_parent_id_has_no_parent(tmp_path):
	root = _span("b7ad6b7169203331", "orders process", 5, parent="")

	assert _rows(day_file([_request(root)]), tmp_path, "SELECT parent_span_id FROM day") == [(None,)]


def test_a_failure_with_only_an_exception_event_has_its_error_type(tmp_path):
	failed = _span(
		"b7ad6b7169203331",
		"orders process",
		5,
		status={"code": 2},
		events=[
			{
				"timeUnixNano": str(START + 500_000_000),
				"name": "exception",
				"attributes": _key_values({"exception.type": "KeyError"}),
			}
		],
	)

	(row,) = _rows(day_file([_request(failed)]), tmp_path, "SELECT status_code, error_type, events FROM day")

	assert row == (
		2,
		"KeyError",
		[
			{
				"time": datetime(2026, 12, 2, 9, 0, 0, 500000),
				"name": "exception",
				"attributes": {"exception.type": "KeyError"},
			}
		],
	)


def test_error_type_on_the_span_comes_before_the_exception_event(tmp_path):
	failed = _span(
		"b7ad6b7169203331",
		"GET /orders",
		2,
		attributes={"error.type": "500"},
		status={"code": 2},
		events=[
			{
				"timeUnixNano": str(START),
				"name": "exception",
				"attributes": _key_values({"exception.type": "KeyError"}),
			}
		],
	)

	assert _rows(day_file([_request(failed)]), tmp_path, "SELECT error_type FROM day") == [("500",)]


def test_every_value_kind_is_kept_and_an_array_or_a_map_is_json_text(tmp_path):
	span = _span(
		"b7ad6b7169203331",
		"orders process",
		5,
		attributes={
			"messaging.system": "rabbitmq",
			"messaging.batch.message_count": 3,
			"app.ratio": 0.25,
			"app.retried": False,
			"app.tags": ["paid", 2, True],
			"app.order": {"lines": 2, "channels": ["web"]},
		},
	)

	(attributes,) = _rows(day_file([_request(span)]), tmp_path, "SELECT attributes FROM day")[0]

	assert attributes == {
		"messaging.system": "rabbitmq",
		"messaging.batch.message_count": "3",
		"app.ratio": "0.25",
		"app.retried": "false",
		"app.tags": '["paid",2,true]',
		"app.order": '{"lines":2,"channels":["web"]}',
	}


def test_a_batch_sent_twice_on_a_days_first_write_is_kept_once(tmp_path):
	batch = _request(
		_span("b7ad6b7169203331", "orders process", 5, parent="00f067aa0ba902b7"),
		_span("c8be7c827a314442", "orders insert", 3, parent="b7ad6b7169203331"),
	)

	data = day_file([batch, batch])

	assert _rows(data, tmp_path, "SELECT span_id FROM day ORDER BY span_id") == [
		("b7ad6b7169203331",),
		("c8be7c827a314442",),
	]


def test_a_repeated_attribute_key_keeps_its_first_value_and_a_missing_key_is_dropped(tmp_path):
	span = _span("b7ad6b7169203331", "orders process", 5)
	span["attributes"] = [
		{"key": "messaging.system", "value": {"stringValue": "rabbitmq"}},
		{"value": {"stringValue": "no key"}},
		{"key": "messaging.system", "value": {"stringValue": "kafka"}},
		{"key": "app.retried", "value": {"boolValue": True}},
	]

	(attributes,) = _rows(day_file([_request(span)]), tmp_path, "SELECT attributes FROM day")[0]

	assert attributes == {"messaging.system": "rabbitmq", "app.retried": "true"}

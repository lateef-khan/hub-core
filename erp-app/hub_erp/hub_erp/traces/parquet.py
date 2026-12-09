# License: MIT
"""Turns a day of spans (OTLP JSON `ExportTraceServiceRequest`s) into one zstd Parquet file, one row per span
(docs/erp-app/traces-shipping.md).

DuckDB reads the OTLP JSON and flattens it in SQL. The file holds OpenTelemetry's own data model only: the columns
keep its field names, in snake_case, and no column needs a key only Hub Core writes, so any span is stored the same
way. The full resource and span attributes stay as maps of text: a text, number or yes/no as its text, and an array or
a map as JSON text, so no value kind is lost. A span's events and links are lists of their own. A few values are also
lifted into columns of their own, so a reader filters on them fast. A span is kept once, by its trace and span id, on
every write: the file a day already has is merged in, so shipping a day again gives the same file.
"""

import json
import os
import tempfile
from collections.abc import Iterable

# The OTLP JSON shape of a request, for DuckDB's `read_json`. A value (`AnyValue`) can hold an array or a map of more
# values, so it is read as JSON.
KEY_VALUES = "STRUCT(key VARCHAR, value JSON)[]"
EVENT = f"STRUCT(timeUnixNano VARCHAR, name VARCHAR, attributes {KEY_VALUES})"
LINK = "STRUCT(traceId VARCHAR, spanId VARCHAR)"
SPAN = (
	"STRUCT(traceId VARCHAR, spanId VARCHAR, parentSpanId VARCHAR, name VARCHAR, kind INTEGER, "
	f"startTimeUnixNano VARCHAR, endTimeUnixNano VARCHAR, attributes {KEY_VALUES}, events {EVENT}[], "
	f"links {LINK}[], status STRUCT(code INTEGER))"
)
REQUEST = (
	f"STRUCT(resource STRUCT(attributes {KEY_VALUES}), "
	f"scopeSpans STRUCT(scope STRUCT(name VARCHAR, version VARCHAR), spans {SPAN}[])[])[]"
)
# How deep an array or a map in a value is written as plain JSON. A value nested deeper keeps its OTLP JSON.
JSON_DEPTH = 3


def _json(value: str, depth: int = JSON_DEPTH) -> str:
	"""SQL: an OTLP `AnyValue` (JSON) as plain JSON text, as OpenTelemetry's collector writes a value as text: an array
	`["a",1]`, a map `{"k":"v"}`."""
	if depth == 0:
		return f"CAST({value} AS VARCHAR)"
	inner = f"e{depth}"
	return f"""coalesce(
		CAST(to_json({value} ->> 'stringValue') AS VARCHAR),
		CAST(TRY_CAST({value} ->> 'intValue' AS HUGEINT) AS VARCHAR),
		CAST(to_json(TRY_CAST({value} ->> 'doubleValue' AS DOUBLE)) AS VARCHAR),
		CAST(TRY_CAST({value} ->> 'boolValue' AS BOOLEAN) AS VARCHAR),
		CAST(to_json({value} ->> 'bytesValue') AS VARCHAR),
		CASE WHEN ({value} -> 'arrayValue') IS NOT NULL THEN '[' || array_to_string(list_transform(
			coalesce(CAST({value} -> 'arrayValue' -> 'values' AS JSON[]), []),
			lambda {inner}: {_json(inner, depth - 1)}), ',') || ']' END,
		CASE WHEN ({value} -> 'kvlistValue') IS NOT NULL THEN '{{' || array_to_string(list_transform(
			coalesce(CAST({value} -> 'kvlistValue' -> 'values' AS JSON[]), []),
			lambda {inner}: CAST(to_json({inner} ->> 'key') AS VARCHAR) || ':' || {_json(f"({inner} -> 'value')", depth - 1)}),
			',') || '}}' END,
		'null')"""


def _text(value: str) -> str:
	"""SQL: an OTLP `AnyValue` (JSON) as text: a text as it is, a number or a yes/no as its text, an array or a map as
	JSON text."""
	return f"""coalesce(
		{value} ->> 'stringValue',
		CAST(TRY_CAST({value} ->> 'intValue' AS HUGEINT) AS VARCHAR),
		CAST(TRY_CAST({value} ->> 'doubleValue' AS DOUBLE) AS VARCHAR),
		CAST(TRY_CAST({value} ->> 'boolValue' AS BOOLEAN) AS VARCHAR),
		{value} ->> 'bytesValue',
		CASE WHEN ({value} -> 'arrayValue') IS NOT NULL OR ({value} -> 'kvlistValue') IS NOT NULL THEN {_json(value)} END)"""


def _as_map(key_values: str) -> str:
	return f"""map_from_entries(list_transform(coalesce({key_values}, []), lambda a: {{
		'k': a.key,
		'v': {_text("a.value")}
	}}))"""


FLATTEN = f"""
WITH requests AS (
	SELECT unnest(resourceSpans) AS resource_spans
	FROM read_json(?, format = 'newline_delimited', maximum_object_size = 67108864,
		columns = {{'resourceSpans': '{REQUEST}'}})
), scopes AS (
	SELECT resource_spans.resource AS resource, unnest(resource_spans.scopeSpans) AS scope_spans FROM requests
), spans AS (
	SELECT resource, scope_spans.scope AS scope, unnest(scope_spans.spans) AS span FROM scopes
), flat AS (
	SELECT
		span,
		scope,
		{_as_map("resource.attributes")} AS resource_attributes,
		{_as_map("span.attributes")} AS attributes,
		list_transform(coalesce(span.events, []), lambda e: {{
			'time': make_timestamp_ns(CAST(e.timeUnixNano AS BIGINT)),
			'name': e.name,
			'attributes': {_as_map("e.attributes")}
		}}) AS events,
		list_transform(coalesce(span.links, []), lambda l: {{'trace_id': l.traceId, 'span_id': l.spanId}}) AS links
	FROM spans
)
SELECT
	span.traceId AS trace_id,
	span.spanId AS span_id,
	nullif(span.parentSpanId, '') AS parent_span_id,
	span.name AS name,
	CAST(span.kind AS UTINYINT) AS kind,
	make_timestamp_ns(CAST(span.startTimeUnixNano AS BIGINT)) AS start_time,
	make_timestamp_ns(CAST(span.endTimeUnixNano AS BIGINT)) AS end_time,
	CAST(coalesce(span.status.code, 0) AS UTINYINT) AS status_code,
	resource_attributes['service.name'] AS service_name,
	resource_attributes['service.namespace'] AS service_namespace,
	resource_attributes['service.version'] AS service_version,
	resource_attributes['deployment.environment.name'] AS deployment_environment_name,
	scope.name AS scope_name,
	scope.version AS scope_version,
	-- OpenTelemetry puts an error's type in `error.type`, or in the `exception.type` of an `exception` event.
	coalesce(
		attributes['error.type'],
		list_filter(events, lambda e: e.name = 'exception')[1].attributes['exception.type']
	) AS error_type,
	resource_attributes,
	attributes,
	events,
	links
FROM flat
"""

# One row per span: a span already in the day's file is replaced by the same span shipped again, and a span sent twice
# (a sender that retries) is kept once.
ONCE = "QUALIFY row_number() OVER (PARTITION BY trace_id, span_id ORDER BY newest DESC) = 1"
NEW = f"SELECT * EXCLUDE (newest) FROM (SELECT *, 1 AS newest FROM new_rows) {ONCE}"
MERGE = f"""
SELECT * EXCLUDE (newest) FROM (
	SELECT *, 1 AS newest FROM new_rows
	UNION ALL BY NAME
	SELECT *, 0 AS newest FROM read_parquet(?)
)
{ONCE}
"""


def day_file(requests: Iterable[dict], existing: bytes | None = None) -> bytes:
	"""The Parquet file of the spans in `requests` (OTLP JSON `ExportTraceServiceRequest`s), merged with `existing`,
	the day's file as it is now in the bucket, when there is one."""
	# Imported here, so a site without the duckdb wheel fails only the nightly ship, not every import of this module.
	import duckdb

	with tempfile.TemporaryDirectory(prefix="hub-traces-") as folder:
		spans = os.path.join(folder, "spans.jsonl")
		with open(spans, "w", encoding="utf-8") as f:
			f.writelines(json.dumps(request, separators=(",", ":")) + "\n" for request in requests)

		connection = duckdb.connect()
		try:
			connection.sql(f"CREATE TEMP TABLE new_rows AS {FLATTEN}", params=[spans])

			if existing is None:
				rows = connection.sql(NEW)
			else:
				old = os.path.join(folder, "old.parquet")
				with open(old, "wb") as f:
					f.write(existing)
				rows = connection.sql(MERGE, params=[old])

			out = os.path.join(folder, "day.parquet")
			rows.order("start_time, trace_id, span_id").write_parquet(out, compression="zstd")
		finally:
			connection.close()

		with open(out, "rb") as f:
			return f.read()

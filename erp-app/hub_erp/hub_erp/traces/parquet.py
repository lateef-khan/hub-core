# License: MIT
"""Turns a day of job spans (OTLP JSON, from `convert`) into one zstd Parquet file, one row per span
(docs/erp-app/traces.md).

DuckDB reads the OTLP JSON and flattens it in SQL. The columns keep OpenTelemetry's own field names, in snake_case.
The full resource and span attributes stay as maps, so nothing is lost; a few are also lifted into columns of their
own, so a reader filters on them fast. The file a day already has is merged in: a span is kept once, by its trace and
span id, so shipping a day again gives the same file.
"""

import json
import os
import tempfile
from collections.abc import Iterable

# The OTLP JSON shape `convert` writes, for DuckDB's `read_json`.
ANY_VALUE = "STRUCT(stringValue VARCHAR, intValue VARCHAR, doubleValue DOUBLE, boolValue BOOLEAN)"
KEY_VALUES = f"STRUCT(key VARCHAR, value {ANY_VALUE})[]"
SPAN = (
	"STRUCT(traceId VARCHAR, spanId VARCHAR, parentSpanId VARCHAR, name VARCHAR, kind INTEGER, "
	f"startTimeUnixNano VARCHAR, endTimeUnixNano VARCHAR, attributes {KEY_VALUES}, status STRUCT(code INTEGER))"
)
REQUEST = (
	f"STRUCT(resource STRUCT(attributes {KEY_VALUES}), "
	f"scopeSpans STRUCT(scope STRUCT(name VARCHAR, version VARCHAR), spans {SPAN}[])[])[]"
)


def _as_map(key_values: str) -> str:
	return f"""map_from_entries(list_transform(coalesce({key_values}, []), lambda a: {{
		'k': a.key,
		'v': coalesce(a.value.stringValue, a.value.intValue, CAST(a.value.doubleValue AS VARCHAR),
			CAST(a.value.boolValue AS VARCHAR))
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
		{_as_map("span.attributes")} AS attributes
	FROM spans
)
SELECT
	span.traceId AS trace_id,
	span.spanId AS span_id,
	span.parentSpanId AS parent_span_id,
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
	-- The operation (the job's method) and the site are on the root span of the trace; an item span gets them from it.
	max(attributes['code.function.name']) OVER (PARTITION BY span.traceId) AS operation,
	max(attributes['hub_core.site']) OVER (PARTITION BY span.traceId) AS site,
	attributes['error.type'] AS error_type,
	resource_attributes,
	attributes
FROM flat
"""

# One row per span: a span already in the day's file is replaced by the same span shipped again.
MERGE = """
SELECT * EXCLUDE (newest) FROM (
	SELECT *, 1 AS newest FROM new_rows
	UNION ALL BY NAME
	SELECT *, 0 AS newest FROM read_parquet(?)
)
QUALIFY row_number() OVER (PARTITION BY trace_id, span_id ORDER BY newest DESC) = 1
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
			rows = connection.sql("SELECT * FROM new_rows")

			if existing is not None:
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

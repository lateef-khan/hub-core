// License: MIT
// DuckDB-WASM in the browser: holds the spans the page loaded, in the tables and views Perspective reads (lib/perspective.js,
// docs/erp-app/traces-page.md, "One set of spans"). Two tables of one row per span, with the day files' columns
// (traces/parquet.py): `day_spans` from the day files, `live_spans` from `get_live_events`. The view `spans` joins them
// and drops a live span a day file already has (same trace and span id). Every span is read the same way, whoever sent
// it: only OpenTelemetry's own data model and semantic conventions (docs/erp-app/traces-spans.md). A trace's entry span
// is a span with no parent, or whose parent is not among the loaded spans of its trace, so a trace whose root is in
// another system has one too.
// `entries` is a table of every entry span, made again from `spans` by `freshRuns` after the spans change: on a year it
// takes about 4 s, and each question is then 10 to 80 times faster than on a view, which DuckDB would make again for
// every question. `runs` is a view of the entry spans that start in the range, `items` one of the other spans of their
// traces, the child spans, and `range_spans` one of every span that starts in the range (see `makeRuns`).
//
// The ERP's own spans (scope `ERP_SCOPE`, which traces/convert.py always sets) also get the ERP's extras: whether a span
// is a job run or an API call, its wait, who started it, and its request id. Every other row has them empty.
//
// The engine and its parquet and json add-ons are served by the ERP itself (`base`, built by assets.mjs): no third-party call.
import * as duckdb from "@duckdb/duckdb-wasm";

// The columns of a day file, in its order (traces/parquet.py `FLATTEN`).
const COLUMNS = `
	trace_id VARCHAR, span_id VARCHAR, parent_span_id VARCHAR, name VARCHAR, kind UTINYINT,
	start_time TIMESTAMP_NS, end_time TIMESTAMP_NS, status_code UTINYINT,
	service_name VARCHAR, service_namespace VARCHAR, service_version VARCHAR, deployment_environment_name VARCHAR,
	scope_name VARCHAR, scope_version VARCHAR, error_type VARCHAR,
	resource_attributes MAP(VARCHAR, VARCHAR), attributes MAP(VARCHAR, VARCHAR),
	events STRUCT(time TIMESTAMP_NS, name VARCHAR, attributes MAP(VARCHAR, VARCHAR))[],
	links STRUCT(trace_id VARCHAR, span_id VARCHAR)[]`;

// The OTLP JSON a live request is in, read and flattened the way the nightly job flattens a day (traces/parquet.py
// `FLATTEN`; keep the two the same). A value (`AnyValue`) can hold an array or a map of more values, so it is read as JSON.
const KEY_VALUES = "STRUCT(key VARCHAR, value JSON)[]";
const EVENT = `STRUCT(timeUnixNano VARCHAR, name VARCHAR, attributes ${KEY_VALUES})`;
const LINK = "STRUCT(traceId VARCHAR, spanId VARCHAR)";
const SPAN = `STRUCT(traceId VARCHAR, spanId VARCHAR, parentSpanId VARCHAR, name VARCHAR, kind INTEGER, startTimeUnixNano VARCHAR, endTimeUnixNano VARCHAR, attributes ${KEY_VALUES}, events ${EVENT}[], links ${LINK}[], status STRUCT(code INTEGER))`;
const REQUEST = `STRUCT(resource STRUCT(attributes ${KEY_VALUES}), scopeSpans STRUCT(scope STRUCT(name VARCHAR, version VARCHAR), spans ${SPAN}[])[])[]`;
// How deep an array or a map in a value is written as plain JSON. A value nested deeper keeps its OTLP JSON.
const JSON_DEPTH = 3;

// An OTLP `AnyValue` (JSON) as plain JSON text, as OpenTelemetry's collector writes a value as text: an array `["a",1]`, a
// map `{"k":"v"}`.
function asJson(value, depth = JSON_DEPTH) {
	if (depth === 0) return `CAST(${value} AS VARCHAR)`;
	const inner = `e${depth}`;
	const entryValue = `(${inner} -> 'value')`;
	return `coalesce(
		CAST(to_json(${value} ->> 'stringValue') AS VARCHAR),
		CAST(TRY_CAST(${value} ->> 'intValue' AS HUGEINT) AS VARCHAR),
		CAST(to_json(TRY_CAST(${value} ->> 'doubleValue' AS DOUBLE)) AS VARCHAR),
		CAST(TRY_CAST(${value} ->> 'boolValue' AS BOOLEAN) AS VARCHAR),
		CAST(to_json(${value} ->> 'bytesValue') AS VARCHAR),
		CASE WHEN (${value} -> 'arrayValue') IS NOT NULL THEN '[' || array_to_string(list_transform(
			coalesce(CAST(${value} -> 'arrayValue' -> 'values' AS JSON[]), []),
			lambda ${inner}: ${asJson(inner, depth - 1)}), ',') || ']' END,
		CASE WHEN (${value} -> 'kvlistValue') IS NOT NULL THEN '{' || array_to_string(list_transform(
			coalesce(CAST(${value} -> 'kvlistValue' -> 'values' AS JSON[]), []),
			lambda ${inner}: CAST(to_json(${inner} ->> 'key') AS VARCHAR) || ':' || ${asJson(entryValue, depth - 1)}),
			',') || '}' END,
		'null')`;
}

// An OTLP `AnyValue` (JSON) as text: a text as it is, a number or a yes/no as its text, an array or a map as JSON text.
const asText = (value) => `coalesce(
	${value} ->> 'stringValue',
	CAST(TRY_CAST(${value} ->> 'intValue' AS HUGEINT) AS VARCHAR),
	CAST(TRY_CAST(${value} ->> 'doubleValue' AS DOUBLE) AS VARCHAR),
	CAST(TRY_CAST(${value} ->> 'boolValue' AS BOOLEAN) AS VARCHAR),
	${value} ->> 'bytesValue',
	CASE WHEN (${value} -> 'arrayValue') IS NOT NULL OR (${value} -> 'kvlistValue') IS NOT NULL THEN ${asJson(value)} END)`;

const asMap = (keyValues) => `map_from_entries(list_transform(coalesce(${keyValues}, []), lambda a: {
	'k': a.key,
	'v': ${asText("a.value")}
}))`;

const flatten = (file) => `
WITH requests AS (
	SELECT unnest(resourceSpans) AS resource_spans
	FROM read_json(${text(file)}, format = 'newline_delimited', maximum_object_size = 67108864, columns = {'resourceSpans': '${REQUEST}'})
), scopes AS (
	SELECT resource_spans.resource AS resource, unnest(resource_spans.scopeSpans) AS scope_spans FROM requests
), spans AS (
	SELECT resource, scope_spans.scope AS scope, unnest(scope_spans.spans) AS span FROM scopes
), flat AS (
	SELECT span, scope, ${asMap("resource.attributes")} AS resource_attributes, ${asMap("span.attributes")} AS attributes,
		list_transform(coalesce(span.events, []), lambda e: {
			'time': make_timestamp_ns(CAST(e.timeUnixNano AS BIGINT)), 'name': e.name, 'attributes': ${asMap("e.attributes")}
		}) AS events,
		list_transform(coalesce(span.links, []), lambda l: {'trace_id': l.traceId, 'span_id': l.spanId}) AS links
	FROM spans
)
SELECT
	span.traceId AS trace_id, span.spanId AS span_id, nullif(span.parentSpanId, '') AS parent_span_id, span.name AS name,
	CAST(span.kind AS UTINYINT) AS kind,
	make_timestamp_ns(CAST(span.startTimeUnixNano AS BIGINT)) AS start_time,
	make_timestamp_ns(CAST(span.endTimeUnixNano AS BIGINT)) AS end_time,
	CAST(coalesce(span.status.code, 0) AS UTINYINT) AS status_code,
	resource_attributes['service.name'] AS service_name, resource_attributes['service.namespace'] AS service_namespace,
	resource_attributes['service.version'] AS service_version,
	resource_attributes['deployment.environment.name'] AS deployment_environment_name,
	scope.name AS scope_name, scope.version AS scope_version,
	coalesce(attributes['error.type'], list_filter(events, lambda e: e.name = 'exception')[1].attributes['exception.type']) AS error_type,
	resource_attributes, attributes, events, links
FROM flat`;

// The scope of the ERP's own spans (traces/convert.py `SCOPE`), and the two kinds of them, a job run and an API call.
export const ERP_SCOPE = "hub_erp.traces";
export const JOB = "job";
export const CALL = "call";
// OpenTelemetry's span kinds (`SpanKind`).
export const SERVER = 2;
const ERROR = 2;

const SETUP = [
	`CREATE TABLE day_spans (${COLUMNS})`,
	`CREATE TABLE live_spans (${COLUMNS})`,
	`CREATE VIEW spans AS
		SELECT * FROM day_spans
		UNION ALL BY NAME
		SELECT * FROM live_spans l WHERE NOT EXISTS (SELECT 1 FROM day_spans d WHERE d.trace_id = l.trace_id AND d.span_id = l.span_id)`,
];

// The old `entries` is dropped first, so only one copy is in memory at a time. `range` (`{ from, to }`, UTC days, both in)
// keeps the entry spans and spans that start in it: the spans not shipped yet can be of a day after it. A span whose parent
// is not loaded (an orphan) is found by an anti-join on the key columns only, so the spans' maps are not copied: on a year it
// takes about 3.6 s, against 2.2 s with no anti-join. `entries` keeps every entry span: a child span is a span with a parent
// that is not an orphan. `first` marks the trace's first root by its start, else its first orphan. `items` is a view, not a
// copy: on a year it would hold about 290 MB more, and an item view asks it in about 2 seconds. Each child span gets the
// operation of its trace's first entry span. A row's `attributes` are JSON text, which Perspective shows as it is and reads
// with `->>` (lib/starter_views.js).
function makeRuns(range) {
	const inTheRange = range ? `WHERE ${inRange(range, "start_time")}` : "";
	return `
	DROP VIEW IF EXISTS range_spans;
	DROP VIEW IF EXISTS items;
	DROP VIEW IF EXISTS runs;
	DROP TABLE IF EXISTS entries;
	CREATE TABLE entries AS
		WITH keyed AS (
			SELECT trace_id, span_id, parent_span_id, status_code, start_time FROM spans
		), orphans AS (
			SELECT trace_id, span_id, status_code, start_time FROM keyed k
			WHERE parent_span_id IS NOT NULL
				AND NOT EXISTS (SELECT 1 FROM keyed p WHERE p.trace_id = k.trace_id AND p.span_id = k.parent_span_id)
		), counted AS (
			SELECT trace_id, count(parent_span_id) AS items, count(parent_span_id) FILTER (WHERE status_code = ${ERROR}) AS failed_items,
				arg_min(span_id, start_time) FILTER (WHERE parent_span_id IS NULL) AS first_root
			FROM keyed GROUP BY trace_id
		), orphaned AS (
			SELECT trace_id, count(*) AS items, count(*) FILTER (WHERE status_code = ${ERROR}) AS failed_items,
				arg_min(span_id, start_time) AS first_orphan
			FROM orphans GROUP BY trace_id
		), entry_spans AS (
			SELECT *, coalesce(scope_name = ${text(ERP_SCOPE)}, false) AS erp,
				TRY_CAST(attributes['http.response.status_code'] AS INTEGER) AS http_status
			FROM (SELECT * FROM spans WHERE parent_span_id IS NULL
				UNION ALL BY NAME SELECT s.* FROM spans s SEMI JOIN orphans o ON o.trace_id = s.trace_id AND o.span_id = s.span_id)
		)
		SELECT s.trace_id, s.span_id, s.name, coalesce(s.attributes['code.function.name'], s.name) AS operation, s.kind,
			s.start_time, s.end_time, s.status_code = ${ERROR} AS failed, s.error_type,
			s.service_name, s.service_version, s.service_namespace, s.deployment_environment_name, s.scope_name,
			(epoch_ns(s.end_time) - epoch_ns(s.start_time)) / 1000 AS duration_us,
			s.attributes['http.request.method'] AS http_method, s.attributes['http.route'] AS http_route, s.http_status,
			TRY_CAST(s.attributes['http.response.body.size'] AS BIGINT) AS body_size,
			coalesce(s.kind = ${SERVER} AND s.http_status BETWEEN 400 AND 499, false) AS refused,
			CASE WHEN s.erp THEN CASE WHEN s.kind = ${SERVER} THEN '${CALL}' ELSE '${JOB}' END END AS erp_kind,
			CASE WHEN s.erp THEN TRY_CAST(s.attributes['hub_core.job.wait_us'] AS BIGINT) END AS wait_us,
			CASE WHEN s.erp THEN s.attributes['hub_core.job.scheduled'] = 'true' END AS scheduled,
			CASE
				WHEN NOT s.erp THEN NULL
				WHEN s.kind = ${SERVER} THEN s.attributes['hub_core.request.auth']
				WHEN s.attributes['hub_core.job.scheduled'] = 'true' THEN 'scheduler'
				ELSE 'enqueued'
			END AS started_by,
			CASE WHEN s.erp THEN s.attributes['hub_core.request_id'] END AS request_id,
			s.parent_span_id, s.span_id = coalesce(c.first_root, o.first_orphan) AS first,
			(coalesce(c.items, 0) - coalesce(o.items, 0))::INTEGER AS items,
			(coalesce(c.failed_items, 0) - coalesce(o.failed_items, 0))::INTEGER AS failed_items,
			${range ? inRange(range, "s.start_time") : "true"} AS in_range
		FROM entry_spans s LEFT JOIN counted c USING (trace_id) LEFT JOIN orphaned o USING (trace_id);
	CREATE VIEW runs AS SELECT * EXCLUDE (in_range) FROM entries WHERE in_range;
	CREATE VIEW items AS
		SELECT s.trace_id, s.span_id, r.operation, s.name AS item, s.start_time, s.end_time,
			(epoch_ns(s.end_time) - epoch_ns(s.start_time)) / 1000 AS duration_us, s.status_code = ${ERROR} AS failed, s.error_type,
			CAST(to_json(s.attributes) AS VARCHAR) AS attributes
		FROM spans s
		JOIN (SELECT trace_id, operation FROM runs WHERE first) r USING (trace_id)
		WHERE s.parent_span_id IS NOT NULL
			AND NOT EXISTS (SELECT 1 FROM entries e WHERE e.parent_span_id IS NOT NULL AND e.trace_id = s.trace_id AND e.span_id = s.span_id);
	CREATE VIEW range_spans AS
		SELECT trace_id, span_id, parent_span_id, name, coalesce(attributes['code.function.name'], name) AS operation, kind,
			start_time, end_time, (epoch_ns(end_time) - epoch_ns(start_time)) / 1000 AS duration_us, status_code = ${ERROR} AS failed,
			error_type, service_name, service_version, service_namespace, deployment_environment_name, scope_name, scope_version,
			CAST(to_json(attributes) AS VARCHAR) AS attributes, CAST(to_json(resource_attributes) AS VARCHAR) AS resource_attributes,
			CAST(to_json(events) AS VARCHAR) AS events, CAST(to_json(links) AS VARCHAR) AS links
		FROM spans ${inTheRange}`;
}

// What the drawer shows of a trace's entry span (components/RunDrawer.vue): moments in milliseconds, numbers as numbers.
const DRAWER_ROW = `
	SELECT trace_id, span_id, kind::INTEGER AS kind, erp_kind, operation, name, scope_name, epoch_ms(start_time)::DOUBLE AS started,
		epoch_ms(end_time)::DOUBLE AS ended, failed, error_type, duration_us::DOUBLE AS duration_us, wait_us::DOUBLE AS wait_us, scheduled,
		started_by, http_method, http_route, http_status, body_size::DOUBLE AS body_size, refused, request_id, items::DOUBLE AS items,
		failed_items::DOUBLE AS failed_items, service_name, service_version, service_namespace, deployment_environment_name
	FROM runs`;

// Starts DuckDB from the files under `base` (an absolute path, such as /assets/hub_erp/frontend/traces/duckdb/).
export async function startDuck(base) {
	const bundle = await duckdb.selectBundle({
		mvp: { mainModule: `${base}duckdb-mvp.wasm`, mainWorker: `${base}duckdb-browser-mvp.worker.js` },
		eh: { mainModule: `${base}duckdb-eh.wasm`, mainWorker: `${base}duckdb-browser-eh.worker.js` },
	});
	const worker = new Worker(bundle.mainWorker);
	const db = new duckdb.AsyncDuckDB(new duckdb.VoidLogger(), worker);
	await db.instantiate(bundle.mainModule);

	const conn = await db.connect();
	const addOns = globalThis.location.origin + base + "ext";
	await conn.query(`SET custom_extension_repository = ${text(addOns)}`);
	return openDuck(db, conn);
}

// Makes the page's tables in a started DuckDB, and gives the page's questions over them. A test opens one on DuckDB's Node build.
export async function openDuck(db, conn) {
	for (const statement of SETUP) await conn.query(statement);
	return new Duck(db, conn);
}

class Duck {
	constructor(db, conn) {
		this.db = db;
		this.conn = conn;
		this.files = 0;
		// The range `runs` and `range_spans` keep (`clear`), or null for every span.
		this.range = null;
		// The making of `entries` (and the views on it) from the spans as they are, or null when the spans changed since.
		this.runsMade = null;
	}

	// Stops the engine's worker, when the page is left. Queries still on their way are dropped with it.
	close() {
		return this.db.terminate();
	}

	// Forgets every span, for a new range (`{ from, to }`, UTC days, both in): `runs` and `range_spans` keep only the rows that
	// start in it.
	async clear(range = null) {
		this.range = range;
		await this.change("DELETE FROM day_spans");
		await this.change("DELETE FROM live_spans");
	}

	// Adds a chunk's day files (`[{ day, bytes }]`, `bytes` the Parquet file) in one insert: one insert a file takes about 5
	// times longer on a year. DuckDB takes each buffer over, so pass copies you no longer need. When the insert fails, each
	// file goes in alone, so one file DuckDB cannot read leaves out only its own day. Gives the days left out.
	async addDayFiles(days) {
		const names = [];
		try {
			for (const { bytes } of days) {
				this.files += 1;
				const name = `day-${this.files}.parquet`;
				await this.db.registerFileBuffer(name, bytes);
				names.push(name);
			}
			if (!names.length) return [];

			try {
				await this.change(insertDays(names));
				return [];
			} catch {
				const refused = [];
				for (const [i, name] of names.entries()) {
					try {
						await this.change(insertDays([name]));
					} catch {
						refused.push(days[i].day);
					}
				}
				return refused;
			}
		} finally {
			for (const name of names) await this.db.dropFile(name);
		}
	}

	// Puts these live requests (OTLP JSON) in place of the live spans held so far.
	async setLive(requests) {
		await this.change("DELETE FROM live_spans");
		if (!requests.length) return;

		this.files += 1;
		const name = `live-${this.files}.jsonl`;
		await this.db.registerFileText(name, requests.map((request) => JSON.stringify(request)).join("\n"));
		try {
			await this.change(`INSERT INTO live_spans BY NAME ${flatten(name)}`);
		} finally {
			await this.db.dropFile(name);
		}
	}

	// One trace, for the drawer: the row of `runs` of its first entry span (null when it is not there), and every span of
	// it, oldest first, with its attributes and events (each event's time in milliseconds).
	async run(traceId) {
		const [run = null] = await this.rows(`${DRAWER_ROW} WHERE trace_id = ${text(traceId)} ORDER BY start_time, span_id LIMIT 1`);
		const spans = await this.rows(`
			SELECT span_id, parent_span_id, name, epoch_ms(start_time)::DOUBLE AS started, epoch_ms(end_time)::DOUBLE AS ended,
				status_code::INTEGER AS status_code, error_type, CAST(to_json(attributes) AS VARCHAR) AS attributes,
				CAST(to_json(list_transform(events, lambda e: {'time': epoch_ms(e.time), 'name': e.name, 'attributes': e.attributes})) AS VARCHAR) AS events
			FROM spans WHERE trace_id = ${text(traceId)} ORDER BY start_time, span_id`);
		return {
			run,
			spans: spans.map((row) => ({ ...row, attributes: JSON.parse(row.attributes || "{}"), events: JSON.parse(row.events || "[]") })),
		};
	}

	async rows(sql) {
		await this.freshRuns();
		return (await this.conn.query(sql)).toArray().map((row) => row.toJSON());
	}

	// A statement that changes the spans. `entries` is marked old when the statement ends, not when it starts: a making of
	// `entries` asked for in between may not hold the change.
	async change(sql) {
		try {
			await this.conn.query(sql);
		} finally {
			this.runsMade = null;
		}
	}

	// Makes `entries` and its views again when the spans changed since they were made. The questions asked at once share one
	// making. Perspective reads them on a connection of its own, so the page calls this before it draws again.
	async freshRuns() {
		if (!this.runsMade) {
			const made = (async () => this.conn.query(makeRuns(this.range)))();
			this.runsMade = made;
			made.catch(() => {
				if (this.runsMade === made) this.runsMade = null;
			});
		}
		await this.runsMade;
	}
}

// The rows that start in the range: `{ from, to }`, UTC days, both in.
function inRange({ from, to }, moment) {
	return `${moment} >= TIMESTAMP ${text(from)} AND ${moment} < TIMESTAMP ${text(to)} + INTERVAL 1 DAY`;
}

function insertDays(names) {
	return `INSERT INTO day_spans BY NAME SELECT * FROM read_parquet([${names.map(text).join(", ")}])`;
}

// A text as an SQL literal.
function text(value) {
	return `'${String(value).replaceAll("'", "''")}'`;
}

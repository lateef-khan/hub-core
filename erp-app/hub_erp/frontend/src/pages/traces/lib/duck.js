// License: MIT
// DuckDB-WASM in the browser: holds the spans the page loaded, in the table and view Perspective reads (lib/perspective.js,
// docs/erp-app/traces-page.md, "One set of runs"). Two tables of one row per span, with the day files' columns
// (traces/parquet.py): `day_spans` from the day files, `live_spans` from `get_live_events`. The view `spans` joins them
// and drops a live span a day file already has (same trace and span id). `runs` is one row per job run or API call of the
// range, the root spans; `items` is one row per item of those runs, the spans with a parent. A root span of
// OpenTelemetry's SERVER kind (2) is an API call; any other root is a job run (CONSUMER, or INTERNAL in a file written
// before calls were kept). `runs` is a table, made again from `spans` by `freshRuns` after the spans change: on a year it
// takes about 3 s, and each question is then 10 to 80 times faster than on a view, which DuckDB would make again for every
// question. `items` is a view on `runs` and `spans` (see `makeRuns`).
//
// The engine and its parquet and json add-ons are served by the ERP itself (`base`, built by assets.mjs): no third-party call.
import * as duckdb from "@duckdb/duckdb-wasm";

// The columns of a day file, in its order (traces/parquet.py `FLATTEN`).
const COLUMNS = `
	trace_id VARCHAR, span_id VARCHAR, parent_span_id VARCHAR, name VARCHAR, kind UTINYINT,
	start_time TIMESTAMP_NS, end_time TIMESTAMP_NS, status_code UTINYINT,
	service_name VARCHAR, service_namespace VARCHAR, service_version VARCHAR, deployment_environment_name VARCHAR,
	scope_name VARCHAR, scope_version VARCHAR, operation VARCHAR, site VARCHAR, error_type VARCHAR,
	resource_attributes MAP(VARCHAR, VARCHAR), attributes MAP(VARCHAR, VARCHAR)`;

// The OTLP JSON a live request is in, read and flattened the way the nightly job flattens a day (traces/parquet.py
// `FLATTEN`; keep the two the same).
const ANY_VALUE = "STRUCT(stringValue VARCHAR, intValue VARCHAR, doubleValue DOUBLE, boolValue BOOLEAN)";
const KEY_VALUES = `STRUCT(key VARCHAR, value ${ANY_VALUE})[]`;
const SPAN = `STRUCT(traceId VARCHAR, spanId VARCHAR, parentSpanId VARCHAR, name VARCHAR, kind INTEGER, startTimeUnixNano VARCHAR, endTimeUnixNano VARCHAR, attributes ${KEY_VALUES}, status STRUCT(code INTEGER))`;
const REQUEST = `STRUCT(resource STRUCT(attributes ${KEY_VALUES}), scopeSpans STRUCT(scope STRUCT(name VARCHAR, version VARCHAR), spans ${SPAN}[])[])[]`;

const asMap = (keyValues) => `map_from_entries(list_transform(coalesce(${keyValues}, []), lambda a: {
	'k': a.key,
	'v': coalesce(a.value.stringValue, a.value.intValue, CAST(a.value.doubleValue AS VARCHAR), CAST(a.value.boolValue AS VARCHAR))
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
	SELECT span, scope, ${asMap("resource.attributes")} AS resource_attributes, ${asMap("span.attributes")} AS attributes FROM spans
)
SELECT
	span.traceId AS trace_id, span.spanId AS span_id, span.parentSpanId AS parent_span_id, span.name AS name,
	CAST(span.kind AS UTINYINT) AS kind,
	make_timestamp_ns(CAST(span.startTimeUnixNano AS BIGINT)) AS start_time,
	make_timestamp_ns(CAST(span.endTimeUnixNano AS BIGINT)) AS end_time,
	CAST(coalesce(span.status.code, 0) AS UTINYINT) AS status_code,
	resource_attributes['service.name'] AS service_name, resource_attributes['service.namespace'] AS service_namespace,
	resource_attributes['service.version'] AS service_version,
	resource_attributes['deployment.environment.name'] AS deployment_environment_name,
	scope.name AS scope_name, scope.version AS scope_version,
	max(attributes['code.function.name']) OVER (PARTITION BY span.traceId) AS operation,
	max(attributes['hub_core.site']) OVER (PARTITION BY span.traceId) AS site,
	attributes['error.type'] AS error_type, resource_attributes, attributes
FROM flat`;

// The two kinds of run, from the root span's OpenTelemetry kind.
export const JOB = "job";
export const CALL = "call";
const SERVER = 2;

const SETUP = [
	`CREATE TABLE day_spans (${COLUMNS})`,
	`CREATE TABLE live_spans (${COLUMNS})`,
	`CREATE VIEW spans AS
		SELECT * FROM day_spans
		UNION ALL BY NAME
		SELECT * FROM live_spans l WHERE NOT EXISTS (SELECT 1 FROM day_spans d WHERE d.trace_id = l.trace_id AND d.span_id = l.span_id)`,
];

// The old `runs` is dropped first, so only one copy is in memory at a time. `range` (`{ from, to }`, UTC days, both in) keeps
// the runs and calls that start in it: the runs not shipped yet can be of a day after it. `items` is a view, not a copy: on a
// year it would hold about 290 MB more, and an item view asks it in about a second. An item's `attributes` are JSON text,
// which Perspective shows as it is and reads with `->>` (lib/starter_views.js).
const makeRuns = (range) => `
	DROP VIEW IF EXISTS items;
	DROP TABLE IF EXISTS runs;
	CREATE TABLE runs AS
		WITH counted AS (
			SELECT trace_id, count(*) AS items, count(*) FILTER (WHERE status_code = 2) AS failed_items
			FROM spans WHERE parent_span_id IS NOT NULL GROUP BY trace_id
		), roots AS (
			SELECT *, coalesce(kind = ${SERVER}, false) AS is_call,
				TRY_CAST(attributes['http.response.status_code'] AS INTEGER) AS http_status
			FROM spans WHERE parent_span_id IS NULL ${range ? `AND ${inRange(range)}` : ""}
		)
		SELECT s.trace_id, s.span_id, s.operation, s.start_time, s.end_time, s.status_code = 2 AS failed, s.error_type,
			s.service_name, s.service_version, s.service_namespace, s.deployment_environment_name,
			(epoch_ns(s.end_time) - epoch_ns(s.start_time)) / 1000 AS duration_us,
			CASE WHEN s.is_call THEN '${CALL}' ELSE '${JOB}' END AS kind,
			TRY_CAST(s.attributes['hub_core.job.wait_us'] AS BIGINT) AS wait_us,
			s.attributes['hub_core.job.scheduled'] = 'true' AS scheduled,
			CASE
				WHEN s.is_call THEN s.attributes['hub_core.request.auth']
				WHEN s.attributes['hub_core.job.scheduled'] = 'true' THEN 'scheduler'
				ELSE 'enqueued'
			END AS started_by,
			s.attributes['http.request.method'] AS http_method, s.attributes['http.route'] AS http_route, s.http_status,
			TRY_CAST(s.attributes['http.response.body.size'] AS BIGINT) AS body_size,
			s.is_call AND s.http_status BETWEEN 400 AND 499 AS refused,
			s.attributes['hub_core.request_id'] AS request_id,
			coalesce(c.items, 0)::INTEGER AS items, coalesce(c.failed_items, 0)::INTEGER AS failed_items
		FROM roots s LEFT JOIN counted c USING (trace_id);
	CREATE VIEW items AS
		SELECT trace_id, span_id, operation, name AS item, start_time, end_time,
			(epoch_ns(end_time) - epoch_ns(start_time)) / 1000 AS duration_us, status_code = 2 AS failed, error_type,
			CAST(to_json(attributes) AS VARCHAR) AS attributes
		FROM spans WHERE parent_span_id IS NOT NULL AND trace_id IN (SELECT trace_id FROM runs)`;

// What the run drawer shows of a run or a call (components/RunDrawer.vue): moments in milliseconds, numbers as numbers.
const DRAWER_ROW = `
	SELECT trace_id, span_id, kind, operation, epoch_ms(start_time)::DOUBLE AS started, epoch_ms(end_time)::DOUBLE AS ended, failed,
		error_type, duration_us::DOUBLE AS duration_us, wait_us::DOUBLE AS wait_us, scheduled, started_by, http_method, http_route,
		http_status, body_size::DOUBLE AS body_size, refused, request_id, items::DOUBLE AS items,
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
		// The range `runs` keeps (`clear`), or null for every run.
		this.range = null;
		// The making of `runs` (and `items` on it) from the spans as they are, or null when the spans changed since.
		this.runsMade = null;
	}

	// Stops the engine's worker, when the page is left. Queries still on their way are dropped with it.
	close() {
		return this.db.terminate();
	}

	// Forgets every span, for a new range (`{ from, to }`, UTC days, both in): `runs` keeps only the runs and calls that start in it.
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

	// One run or call, for the drawer: its row of `runs` (null when it is not there), and every span of it, oldest first, with
	// its attributes.
	async run(traceId) {
		const [run = null] = await this.rows(`${DRAWER_ROW} WHERE trace_id = ${text(traceId)}`);
		const spans = await this.rows(`
			SELECT span_id, parent_span_id, name, epoch_ms(start_time)::DOUBLE AS started, epoch_ms(end_time)::DOUBLE AS ended,
				status_code::INTEGER AS status_code, error_type, CAST(to_json(attributes) AS VARCHAR) AS attributes
			FROM spans WHERE trace_id = ${text(traceId)} ORDER BY parent_span_id NULLS FIRST, start_time, span_id`);
		return { run, spans: spans.map((row) => ({ ...row, attributes: JSON.parse(row.attributes || "{}") })) };
	}

	async rows(sql) {
		await this.freshRuns();
		return (await this.conn.query(sql)).toArray().map((row) => row.toJSON());
	}

	// A statement that changes the spans. `runs` is marked old when the statement ends, not when it starts: a making of
	// `runs` asked for in between may not hold the change.
	async change(sql) {
		try {
			await this.conn.query(sql);
		} finally {
			this.runsMade = null;
		}
	}

	// Makes `runs` and `items` again when the spans changed since they were made. The questions asked at once share one
	// making. Perspective reads the two on a connection of its own, so the page calls this before it draws again.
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

// The runs and calls that start in the range: `{ from, to }`, UTC days, both in.
function inRange({ from, to }) {
	return `start_time >= TIMESTAMP ${text(from)} AND start_time < TIMESTAMP ${text(to)} + INTERVAL 1 DAY`;
}

// Day files written by an older nightly job can lack a column: each column is matched by its name, and is empty where a
// file has none.
function insertDays(names) {
	return `INSERT INTO day_spans BY NAME SELECT * FROM read_parquet([${names.map(text).join(", ")}], union_by_name = true)`;
}

// A text as an SQL literal.
function text(value) {
	return `'${String(value).replaceAll("'", "''")}'`;
}

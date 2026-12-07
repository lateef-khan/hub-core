// License: MIT
// DuckDB-WASM in the browser: holds the spans the page loaded, and answers the page's questions in SQL
// (docs/erp-app/traces-reading.md, "The page"). Two tables of one row per span, with the day files' columns
// (traces/parquet.py): `day_spans` from the day files, `live_spans` from `get_live_events`. The view `spans` joins them
// and drops a live span a day file already has (same trace and span id); `runs` is one row per job run or API call, the
// root spans. A root span of OpenTelemetry's SERVER kind (2) is an API call; any other root is a job run (CONSUMER, or
// INTERNAL in a file written before calls were kept). `runs` is a table, made again from `spans` before the first
// question after the spans change: on a year it takes about 3 s, and each question is then 10 to 80 times faster than on
// a view, which DuckDB would make again for every question.
//
// The engine and its parquet and json add-ons are served by the ERP itself (`base`, built by assets.mjs): no third-party call.
import * as duckdb from "@duckdb/duckdb-wasm";

import { COLORED, NAME, NO_VALUE, OTHER, RESULT } from "./breakdown.js";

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

// Who started a run or a call (the Started by filter): the values of the `runs` table's `started_by` each one keeps. A job
// run is started by the scheduler or enqueued; a call says how its caller signed in (traces/calls.py).
export const STARTED_BY = {
	scheduler: ["scheduler"],
	enqueued: ["enqueued"],
	api_key: ["token", "basic"],
	oauth: ["bearer"],
	guest: ["guest"],
	session: ["session"],
};

const SETUP = [
	`CREATE TABLE day_spans (${COLUMNS})`,
	`CREATE TABLE live_spans (${COLUMNS})`,
	`CREATE VIEW spans AS
		SELECT * FROM day_spans
		UNION ALL BY NAME
		SELECT * FROM live_spans l WHERE NOT EXISTS (SELECT 1 FROM day_spans d WHERE d.trace_id = l.trace_id AND d.span_id = l.span_id)`,
];

// The old `runs` is dropped first, so only one copy of it is in memory at a time.
const MAKE_RUNS = `
	DROP TABLE IF EXISTS runs;
	CREATE TABLE runs AS
		WITH items AS (
			SELECT trace_id, count(*) AS items, count(*) FILTER (WHERE status_code = 2) AS failed_items
			FROM spans WHERE parent_span_id IS NOT NULL GROUP BY trace_id
		), roots AS (
			SELECT *, coalesce(kind = ${SERVER}, false) AS is_call,
				TRY_CAST(attributes['http.response.status_code'] AS INTEGER) AS http_status
			FROM spans WHERE parent_span_id IS NULL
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
			coalesce(i.items, 0) AS items, coalesce(i.failed_items, 0) AS failed_items
		FROM roots s LEFT JOIN items i USING (trace_id)`;

// The columns the run table can sort on, and their SQL.
const SORTS = { started: "start_time", operation: "operation", duration: "duration_us", wait: "wait_us", items: "items" };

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
		// The making of `runs` from the spans as they are, or null when the spans changed since.
		this.runsMade = null;
	}

	// Stops the engine's worker, when the page is left. Queries still on their way are dropped with it.
	close() {
		return this.db.terminate();
	}

	// Forgets every span, for a new range.
	async clear() {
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

	// The values each filter can take, from the runs of the range.
	async options(range) {
		const where = whereOf({ range });
		const values = async (column) =>
			(await this.rows(`SELECT DISTINCT ${column} AS v FROM runs ${where} AND ${column} IS NOT NULL ORDER BY 1`)).map((row) => row.v);
		const itemOperations = await this.rows(`
			SELECT DISTINCT operation AS v FROM spans
			WHERE parent_span_id IS NOT NULL AND operation IS NOT NULL AND trace_id IN (SELECT trace_id FROM runs ${where}) ORDER BY 1`);
		return {
			operations: await values("operation"),
			errorTypes: await values("error_type"),
			services: await values("service_name"),
			itemOperations: itemOperations.map((row) => row.v),
		};
	}

	// What the items of one operation (a root span's `code.function.name`, the `operation` column) carry, in the filtered runs: each
	// item name with its count, and each
	// key of their attributes, per item name, with how many items have it, how many values it has and its 3 most common.
	async itemFields(filters, operation) {
		const items = itemsOf(filters, { operation });
		const kinds = await this.rows(`SELECT name AS item, count(*)::DOUBLE AS items FROM (${items}) GROUP BY 1 ORDER BY 2 DESC, 1`);
		const fields = await this.rows(`
			WITH pairs AS (
				SELECT name, unnest(map_keys(attributes)) AS k, unnest(map_values(attributes)) AS v FROM (${items})
			), counted AS (
				SELECT name, k, v, count(*) AS n FROM pairs GROUP BY ALL
			)
			SELECT name AS item, k AS field, sum(n)::DOUBLE AS items, count(*)::DOUBLE AS "values",
				list(v ORDER BY n DESC, v)[1:3] AS samples
			FROM counted GROUP BY ALL ORDER BY item, items DESC, field`);
		return { kinds, fields: fields.map((row) => ({ ...row, samples: [...(row.samples ?? [])] })) };
	}

	// The filtered runs' items of one operation (of the item name `item`, or all) a day (or a week) by the value of `field`, on the item's own
	// day: the 8 values most items have (`COLORED`), then Other for the rest and (no value) for the items without it. A period with no
	// item has a row with no bucket. Also gives how many values the field has, and the values with a bucket of their own.
	async itemsPerPeriod(filters, grain, { operation, item, field }) {
		const items = `SELECT date_trunc(${text(grain)}, start_time)::DATE AS period, ${valueOf(field)} AS v FROM (${itemsOf(filters, { operation, item })})`;
		const [{ values }] = await this.rows(`SELECT count(DISTINCT v)::DOUBLE AS "values" FROM (${items})`);
		const top = (
			await this.rows(`SELECT v FROM (${items}) WHERE v IS NOT NULL GROUP BY v ORDER BY count(*) DESC, v LIMIT ${COLORED}`)
		).map((row) => row.v);
		const bucket = `CASE WHEN v IS NULL THEN ${text(NO_VALUE)} WHEN v IN (${top.map(text).join(", ") || "NULL"}) THEN v ELSE ${text(OTHER)} END`;
		const rows = await this.rows(`
			WITH periods AS (${periodsOf(filters.range, grain)}), counted AS (
				SELECT period, ${bucket} AS bucket, count(*)::DOUBLE AS n FROM (${items}) GROUP BY ALL
			)
			SELECT strftime(p.period, '%Y-%m-%d') AS period, c.bucket, c.n
			FROM periods p LEFT JOIN counted c USING (period) ORDER BY p.period, c.bucket`);
		return { rows, values, top };
	}

	// The numbers of the cards, over the filtered runs and calls: `runs` counts both, `job_runs` and `calls` each kind.
	async totals(filters) {
		const [row] = await this.rows(`
			SELECT count(*)::DOUBLE AS runs, count(*) FILTER (WHERE kind = '${JOB}')::DOUBLE AS job_runs,
				count(*) FILTER (WHERE kind = '${CALL}')::DOUBLE AS calls,
				count(*) FILTER (WHERE failed)::DOUBLE AS failed, count(*) FILTER (WHERE failed AND kind = '${JOB}')::DOUBLE AS failed_runs,
				count(*) FILTER (WHERE failed AND kind = '${CALL}')::DOUBLE AS failed_calls, count(*) FILTER (WHERE refused)::DOUBLE AS refused,
				count(DISTINCT operation)::DOUBLE AS operations,
				count(DISTINCT operation) FILTER (WHERE kind = '${JOB}')::DOUBLE AS job_operations,
				count(DISTINCT operation) FILTER (WHERE kind = '${CALL}')::DOUBLE AS call_operations,
				count(DISTINCT operation) FILTER (WHERE failed)::DOUBLE AS failing_operations,
				quantile_cont(duration_us, 0.95)::DOUBLE AS duration_p95, max(duration_us)::DOUBLE AS duration_max,
				quantile_cont(wait_us, 0.95)::DOUBLE AS wait_p95, max(wait_us)::DOUBLE AS wait_max
			FROM runs ${whereOf(filters)}`);
		return row;
	}

	// One row a day (or a week, `grain`) of the range, with the days that have no run: the job runs and the calls that did
	// not fail, the failed ones of both, and the p95 duration.
	async perPeriod(filters, grain) {
		return this.rows(`
			WITH periods AS (${periodsOf(filters.range, grain)}), counted AS (
				SELECT date_trunc(${text(grain)}, start_time)::DATE AS period,
					count(*) FILTER (WHERE NOT failed AND kind = '${JOB}')::DOUBLE AS jobs,
					count(*) FILTER (WHERE NOT failed AND kind = '${CALL}')::DOUBLE AS calls, count(*) FILTER (WHERE failed)::DOUBLE AS failed,
					(quantile_cont(duration_us, 0.95) / 1e6)::DOUBLE AS duration_p95
				FROM runs ${whereOf(filters)} GROUP BY 1
			)
			SELECT strftime(p.period, '%Y-%m-%d') AS period, coalesce(c.jobs, 0) AS jobs, coalesce(c.calls, 0) AS calls,
				coalesce(c.failed, 0) AS failed,
				coalesce(c.duration_p95, 0) AS duration_p95
			FROM periods p LEFT JOIN counted c USING (period) ORDER BY p.period`);
	}

	// A page of the filtered runs, newest first unless `sort` says other.
	async runs(filters, { sort = { id: "started", desc: true }, offset = 0, limit = 100 } = {}) {
		const column = SORTS[sort.id] ?? SORTS.started;
		return this.rows(`
			SELECT trace_id, span_id, kind, operation, epoch_ms(start_time)::DOUBLE AS started, epoch_ms(end_time)::DOUBLE AS ended, failed,
				error_type, duration_us::DOUBLE AS duration_us, wait_us::DOUBLE AS wait_us, scheduled, started_by, http_method, http_route,
				http_status, body_size::DOUBLE AS body_size, refused, request_id, items::DOUBLE AS items,
				failed_items::DOUBLE AS failed_items, service_name, service_version, service_namespace, deployment_environment_name
			FROM runs ${whereOf(filters)}
			ORDER BY ${column} ${sort.desc ? "DESC" : "ASC"} NULLS LAST, trace_id
			LIMIT ${Number(limit)} OFFSET ${Number(offset)}`);
	}

	// Every span of one run, oldest first, with its attributes.
	async run(traceId) {
		const rows = await this.rows(`
			SELECT span_id, parent_span_id, name, epoch_ms(start_time)::DOUBLE AS started, epoch_ms(end_time)::DOUBLE AS ended,
				status_code::INTEGER AS status_code, error_type, CAST(to_json(attributes) AS VARCHAR) AS attributes
			FROM spans WHERE trace_id = ${text(traceId)} ORDER BY parent_span_id NULLS FIRST, start_time, span_id`);
		return rows.map((row) => ({ ...row, attributes: JSON.parse(row.attributes || "{}") }));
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

	// Makes `runs` again when the spans changed since it was made. The questions asked at once share one making.
	async freshRuns() {
		if (!this.runsMade) {
			const made = (async () => this.conn.query(MAKE_RUNS))();
			this.runsMade = made;
			made.catch(() => {
				if (this.runsMade === made) this.runsMade = null;
			});
		}
		await this.runsMade;
	}
}

// The WHERE of the runs and calls the filters keep. `range` is `{ from, to }` (UTC days, both in); every other filter is
// optional. `kind` is `JOB`, `CALL` or "all"; `startedBy` a key of `STARTED_BY` or "all". `itemMatch` (`{ operation, item,
// field, bucket, top }`, from a click on the Items card's legend) keeps the runs with an item of that operation in that
// bucket: a value, Other (a value not in `top`) or (no value).
export function whereOf({ range, kind, operations, result, errorTypes, startedBy, services, itemMatch } = {}) {
	const terms = [];
	if (range) {
		terms.push(`start_time >= TIMESTAMP ${text(range.from)}`, `start_time < TIMESTAMP ${text(range.to)} + INTERVAL 1 DAY`);
	}
	if (kind === JOB || kind === CALL) terms.push(`kind = ${text(kind)}`);
	if (operations?.length) terms.push(`operation IN (${operations.map(text).join(", ")})`);
	if (errorTypes?.length) terms.push(`error_type IN (${errorTypes.map(text).join(", ")})`);
	if (services?.length) terms.push(`service_name IN (${services.map(text).join(", ")})`);
	if (result === "ok") terms.push("NOT failed");
	if (result === "failed") terms.push("failed");
	if (STARTED_BY[startedBy]) terms.push(`started_by IN (${STARTED_BY[startedBy].map(text).join(", ")})`);
	if (itemMatch) {
		terms.push(`trace_id IN (SELECT trace_id FROM spans WHERE ${itemTerms(itemMatch)} AND ${inBucket(itemMatch)})`);
	}

	return `WHERE ${terms.length ? terms.join(" AND ") : "true"}`;
}

// The items of one operation in the runs the filters keep (`itemMatch` aside), of the item name `item` or all, that start
// in the range.
function itemsOf({ itemMatch, ...filters }, { operation, item = null }) {
	const { from, to } = filters.range;
	return `
		SELECT * FROM spans
		WHERE ${itemTerms({ operation, item })}
			AND start_time >= TIMESTAMP ${text(from)} AND start_time < TIMESTAMP ${text(to)} + INTERVAL 1 DAY
			AND trace_id IN (SELECT trace_id FROM runs ${whereOf(filters)})`;
}

// An item is any span with a parent: of the operation (a root span's `code.function.name`, which every span of the run
// has as `operation`), and of the item name `item` when given.
function itemTerms({ operation, item }) {
	return [
		"parent_span_id IS NOT NULL",
		...(operation ? [`operation = ${text(operation)}`] : []),
		...(item ? [`name = ${text(item)}`] : []),
	].join(" AND ");
}

// The value of an item's field (lib/breakdown.js): its result, its item name, or a key of its attributes.
function valueOf(field) {
	if (field === RESULT) return "CASE WHEN status_code = 2 THEN 'failed' ELSE 'ok' END";
	if (field === NAME) return "name";
	return `attributes[${text(field)}]`;
}

function inBucket({ field, bucket, top = [] }) {
	const value = valueOf(field);
	if (bucket === NO_VALUE) return `${value} IS NULL`;
	if (bucket === OTHER) return top.length ? `${value} NOT IN (${top.map(text).join(", ")})` : `${value} IS NOT NULL`;
	return `${value} = ${text(bucket)}`;
}

// Every day (or week) of the range, as `period`, so a period with no run still has its row.
function periodsOf({ from, to }, grain) {
	const step = grain === "week" ? "7 DAY" : "1 DAY";
	return `SELECT unnest(generate_series(date_trunc(${text(grain)}, DATE ${text(from)}), DATE ${text(to)}, INTERVAL ${step}))::DATE AS period`;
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

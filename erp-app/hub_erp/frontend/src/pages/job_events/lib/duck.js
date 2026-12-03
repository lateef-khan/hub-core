// License: MIT
// DuckDB-WASM in the browser: holds the job spans the page loaded, and answers the page's questions in SQL
// (docs/erp-app/job-events-reading.md, "The page"). Two tables of one row per span, with the day files' columns
// (job_events/parquet.py): `day_spans` from the day files, `live_spans` from `get_live_events`. The view `spans` joins them
// and drops a live span a day file already has (same trace and span id); `runs` is one row per job run, the root spans.
//
// The engine and its parquet and json add-ons are served by the ERP itself (`base`, built by assets.mjs): no third-party call.
import * as duckdb from "@duckdb/duckdb-wasm";

// The columns of a day file, in its order (job_events/parquet.py `FLATTEN`).
const COLUMNS = `
	trace_id VARCHAR, span_id VARCHAR, parent_span_id VARCHAR, name VARCHAR, kind UTINYINT,
	start_time TIMESTAMP_NS, end_time TIMESTAMP_NS, status_code UTINYINT,
	service_name VARCHAR, service_namespace VARCHAR, service_version VARCHAR, deployment_environment_name VARCHAR,
	scope_name VARCHAR, scope_version VARCHAR, job VARCHAR, site VARCHAR, error_type VARCHAR,
	resource_attributes MAP(VARCHAR, VARCHAR), attributes MAP(VARCHAR, VARCHAR)`;

// The OTLP JSON a live request is in, read and flattened the way the nightly job flattens a day (job_events/parquet.py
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
	max(attributes['code.function.name']) OVER (PARTITION BY span.traceId) AS job,
	max(attributes['hub_core.site']) OVER (PARTITION BY span.traceId) AS site,
	attributes['error.type'] AS error_type, resource_attributes, attributes
FROM flat`;

const SETUP = [
	`CREATE TABLE day_spans (${COLUMNS})`,
	`CREATE TABLE live_spans (${COLUMNS})`,
	`CREATE VIEW spans AS
		SELECT * FROM day_spans
		UNION ALL BY NAME
		SELECT * FROM live_spans l WHERE NOT EXISTS (SELECT 1 FROM day_spans d WHERE d.trace_id = l.trace_id AND d.span_id = l.span_id)`,
	`CREATE VIEW runs AS
		WITH items AS (
			SELECT trace_id, count(*) AS items, count(*) FILTER (WHERE status_code = 2) AS failed_items
			FROM spans WHERE parent_span_id IS NOT NULL GROUP BY trace_id
		)
		SELECT s.trace_id, s.span_id, s.job, s.start_time, s.end_time, s.status_code = 2 AS failed, s.error_type,
			s.service_name, s.service_version, s.service_namespace, s.deployment_environment_name,
			(epoch_ns(s.end_time) - epoch_ns(s.start_time)) / 1000 AS duration_us,
			TRY_CAST(s.attributes['hub_core.job.wait_us'] AS BIGINT) AS wait_us,
			s.attributes['hub_core.job.scheduled'] = 'true' AS scheduled,
			coalesce(i.items, 0) AS items, coalesce(i.failed_items, 0) AS failed_items
		FROM spans s LEFT JOIN items i USING (trace_id)
		WHERE s.parent_span_id IS NULL`,
];

// The columns the run table can sort on, and their SQL.
const SORTS = { started: "start_time", job: "job", duration: "duration_us", wait: "wait_us", items: "items" };

// Starts DuckDB from the files under `base` (an absolute path, such as /assets/hub_erp/frontend/job_events/duckdb/).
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
	for (const statement of SETUP) await conn.query(statement);

	return new Duck(db, conn);
}

class Duck {
	constructor(db, conn) {
		this.db = db;
		this.conn = conn;
		this.files = 0;
	}

	// Stops the engine's worker, when the page is left. Queries still on their way are dropped with it.
	close() {
		return this.db.terminate();
	}

	// Forgets every span, for a new range.
	async clear() {
		await this.conn.query("DELETE FROM day_spans");
		await this.conn.query("DELETE FROM live_spans");
	}

	// Adds a day file's spans. `bytes` is the Parquet file; DuckDB takes the buffer over, so pass a copy you no longer need.
	async addDayFile(bytes) {
		this.files += 1;
		const name = `day-${this.files}.parquet`;
		await this.db.registerFileBuffer(name, bytes);
		try {
			await this.conn.query(`INSERT INTO day_spans BY NAME SELECT * FROM read_parquet(${text(name)})`);
		} finally {
			await this.db.dropFile(name);
		}
	}

	// Puts these live requests (OTLP JSON) in place of the live spans held so far.
	async setLive(requests) {
		await this.conn.query("DELETE FROM live_spans");
		if (!requests.length) return;

		this.files += 1;
		const name = `live-${this.files}.jsonl`;
		await this.db.registerFileText(name, requests.map((request) => JSON.stringify(request)).join("\n"));
		try {
			await this.conn.query(`INSERT INTO live_spans BY NAME ${flatten(name)}`);
		} finally {
			await this.db.dropFile(name);
		}
	}

	// The values each filter can take, from the runs of the range.
	async options(range) {
		const where = whereOf({ range });
		const values = async (column) =>
			(await this.rows(`SELECT DISTINCT ${column} AS v FROM runs ${where} AND ${column} IS NOT NULL ORDER BY 1`)).map((row) => row.v);
		return { jobs: await values("job"), errorTypes: await values("error_type"), services: await values("service_name") };
	}

	// The five numbers over the filtered runs.
	async totals(filters) {
		const [row] = await this.rows(`
			SELECT count(*)::DOUBLE AS runs, count(*) FILTER (WHERE failed)::DOUBLE AS failed,
				count(DISTINCT job)::DOUBLE AS jobs, count(DISTINCT job) FILTER (WHERE failed)::DOUBLE AS failing_jobs,
				quantile_cont(duration_us, 0.95)::DOUBLE AS duration_p95, max(duration_us)::DOUBLE AS duration_max,
				quantile_cont(wait_us, 0.95)::DOUBLE AS wait_p95, max(wait_us)::DOUBLE AS wait_max
			FROM runs ${whereOf(filters)}`);
		return row;
	}

	// One row a day (or a week, `grain`) of the range, with the days that have no run: OK and failed runs, and the p95 duration.
	async perPeriod(filters, grain) {
		const { from, to } = filters.range;
		const step = grain === "week" ? "7 DAY" : "1 DAY";
		return this.rows(`
			WITH periods AS (
				SELECT unnest(generate_series(date_trunc(${text(grain)}, DATE ${text(from)}), DATE ${text(to)}, INTERVAL ${step}))::DATE AS period
			), counted AS (
				SELECT date_trunc(${text(grain)}, start_time)::DATE AS period,
					count(*) FILTER (WHERE NOT failed)::DOUBLE AS ok, count(*) FILTER (WHERE failed)::DOUBLE AS failed,
					(quantile_cont(duration_us, 0.95) / 1e6)::DOUBLE AS duration_p95
				FROM runs ${whereOf(filters)} GROUP BY 1
			)
			SELECT strftime(p.period, '%Y-%m-%d') AS period, coalesce(c.ok, 0) AS ok, coalesce(c.failed, 0) AS failed,
				coalesce(c.duration_p95, 0) AS duration_p95
			FROM periods p LEFT JOIN counted c USING (period) ORDER BY p.period`);
	}

	// A page of the filtered runs, newest first unless `sort` says other.
	async runs(filters, { sort = { id: "started", desc: true }, offset = 0, limit = 100 } = {}) {
		const column = SORTS[sort.id] ?? SORTS.started;
		return this.rows(`
			SELECT trace_id, span_id, job, epoch_ms(start_time)::DOUBLE AS started, epoch_ms(end_time)::DOUBLE AS ended, failed,
				error_type, duration_us::DOUBLE AS duration_us, wait_us::DOUBLE AS wait_us, scheduled, items::DOUBLE AS items,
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
		return (await this.conn.query(sql)).toArray().map((row) => row.toJSON());
	}
}

// The WHERE of the runs the filters keep. `range` is `{ from, to }` (UTC days, both in); every other filter is optional.
export function whereOf({ range, jobs, result, errorTypes, startedBy, services } = {}) {
	const terms = [];
	if (range) {
		terms.push(`start_time >= TIMESTAMP ${text(range.from)}`, `start_time < TIMESTAMP ${text(range.to)} + INTERVAL 1 DAY`);
	}
	if (jobs?.length) terms.push(`job IN (${jobs.map(text).join(", ")})`);
	if (errorTypes?.length) terms.push(`error_type IN (${errorTypes.map(text).join(", ")})`);
	if (services?.length) terms.push(`service_name IN (${services.map(text).join(", ")})`);
	if (result === "ok") terms.push("NOT failed");
	if (result === "failed") terms.push("failed");
	if (startedBy === "scheduler") terms.push("scheduled");
	if (startedBy === "enqueued") terms.push("NOT coalesce(scheduled, false)");

	return `WHERE ${terms.length ? terms.join(" AND ") : "true"}`;
}

// A text as an SQL literal.
function text(value) {
	return `'${String(value).replaceAll("'", "''")}'`;
}

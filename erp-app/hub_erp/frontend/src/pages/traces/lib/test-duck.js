// License: MIT
// For the tests: the page's DuckDB (lib/duck.js) on DuckDB's Node build, the same engine version as the browser's, with spans
// written the way the nightly job writes them. A test file that imports this runs in Node (`@vitest-environment node`):
// DuckDB loads its parquet and json add-ons there, not under jsdom.
import { cpSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { afterAll } from "vitest";

import { openDuck } from "./duck.js";

const require = createRequire(import.meta.url);
const DIST = path.dirname(require.resolve("@duckdb/duckdb-wasm/dist/duckdb-node-blocking.cjs"));

// The parquet and json add-ons the page ships (assets.mjs), where the Node build looks for them, so a test needs no network.
const ADD_ONS = mkdtempSync(path.join(os.tmpdir(), "traces-duckdb-"));
cpSync(path.join(import.meta.dirname, "..", "duckdb-ext", "v1.5.4"), path.join(ADD_ONS, "extensions.duckdb.org", "v1.5.4"), { recursive: true });
afterAll(() => rmSync(ADD_ONS, { recursive: true, force: true }));

// A page's DuckDB with these rows (`span`) in its day files' table.
export async function duckWith(rows) {
	const { db, conn } = await nodeDuck();
	const opened = await openDuck(db, conn);
	if (rows.length) await conn.query(`INSERT INTO day_spans (${SPAN_COLUMNS}) VALUES ${rows.join(", ")}`);
	return opened;
}

async function nodeDuck() {
	const duckdb = require("@duckdb/duckdb-wasm/dist/duckdb-node-blocking.cjs");
	const db = await duckdb.createDuckDB(
		{
			mvp: { mainModule: path.join(DIST, "duckdb-mvp.wasm"), mainWorker: path.join(DIST, "duckdb-node-mvp.worker.cjs") },
			eh: { mainModule: path.join(DIST, "duckdb-eh.wasm"), mainWorker: path.join(DIST, "duckdb-node-eh.worker.cjs") },
		},
		new duckdb.VoidLogger(),
		duckdb.NODE_RUNTIME
	);
	await db.instantiate();
	const conn = db.connect();
	await conn.query(`SET extension_directory = '${ADD_ONS}'`);
	return { db, conn };
}

// A day file (Parquet) of these rows, as the nightly job writes one. The Node build writes to the disk.
let dayFiles = 0;
let writer;
export async function dayFile(rows) {
	if (!writer) {
		writer = await nodeDuck();
		await openDuck(writer.db, writer.conn);
	}
	const { conn } = writer;
	await conn.query("DELETE FROM day_spans");
	await conn.query(`INSERT INTO day_spans (${SPAN_COLUMNS}) VALUES ${rows.join(", ")}`);
	dayFiles += 1;
	const file = path.join(ADD_ONS, `day-${dayFiles}.parquet`);
	await conn.query(`COPY day_spans TO '${file}' (FORMAT parquet)`);
	return readFileSync(file);
}

export const JOB = "acme_custom.mail.jobs.draft_replies";
export const OTHER_JOB = "acme_custom.orders.jobs.push_orders";
export const ORDERS = "acme_custom.api.orders";
export const REPLY = "acme_custom.mail.draft_reply";

// The ERP's own spans carry its scope (traces/convert.py `SCOPE`).
const ERP = "hub_erp.traces";

// An ERP job run's span: named by its method, which is also its `code.function.name`.
export function run(trace, operation, start, options = {}) {
	return span({ trace, name: operation, start, ...options, attributes: { "code.function.name": operation, ...options.attributes } });
}

// A child span of an ERP run or call.
export function item(trace, id, name, start, attributes, { failed = false } = {}) {
	return span({ trace, id, parent: trace, name, kind: 1, start, attributes, status: failed ? 2 : 0 });
}

// An API call's span, as traces/convert.py writes it: SERVER kind, OpenTelemetry's HTTP attributes, and an error only
// on a 5xx.
export function call(trace, start, { auth, status, method = "POST", failed = false, operation = ORDERS, seconds = 1 }) {
	return span({
		trace,
		name: `${method} /api/method/${operation}`,
		kind: 2,
		start,
		seconds,
		status: failed ? 2 : 0,
		errorType: failed ? String(status) : null,
		attributes: {
			"code.function.name": operation,
			"http.request.method": method,
			"http.route": `/api/method/${operation}`,
			"http.response.status_code": String(status),
			"hub_core.request.auth": auth,
			"hub_core.request_id": `${trace}-request`,
		},
	});
}

const nanos = (at) => String(BigInt(Date.parse(`${at.replace(" ", "T")}Z`)) * 1_000_000n);

// An OTLP JSON request of these spans (`{ trace, id, parent, name, kind, start, seconds, attributes, events, status }`,
// `attributes` as OTLP `KeyValue`s), as `get_live_events` gives it or another system sends it.
export function request(spans, { service = "acme", scope = ERP } = {}) {
	return {
		resourceSpans: [
			{
				resource: { attributes: [{ key: "service.name", value: { stringValue: service } }] },
				scopeSpans: [
					{
						scope: { name: scope },
						spans: spans.map(({ trace, id = trace, parent, name, kind, start, seconds = 1, attributes = [], events = [], status = 0 }) => ({
							traceId: trace,
							spanId: id,
							...(parent ? { parentSpanId: parent } : {}),
							name,
							kind,
							startTimeUnixNano: nanos(start),
							endTimeUnixNano: String(BigInt(nanos(start)) + BigInt(seconds) * 1_000_000_000n),
							attributes,
							events: events.map(({ at, ...event }) => ({ timeUnixNano: nanos(at), ...event })),
							status: { code: status },
						})),
					},
				],
			},
		],
	};
}

// An OTLP JSON request of one API call, as `get_live_events` gives it.
export function liveCall(trace, start) {
	const attribute = (key, value) => ({ key, value: { stringValue: value } });
	return request([
		{
			trace,
			name: `POST /api/method/${ORDERS}`,
			kind: 2,
			start,
			attributes: [attribute("code.function.name", ORDERS), attribute("http.response.status_code", "200")],
		},
	]);
}

const SPAN_COLUMNS = "trace_id, span_id, parent_span_id, name, kind, start_time, end_time, status_code, service_name, scope_name, error_type, attributes";

// One span's row: it lasts `seconds`. A span is the ERP's own unless `scope` says another.
export function span({ trace, id = trace, parent = null, name, kind = null, start, seconds = 1, attributes = {}, status = 0, errorType = null, service = "acme", scope = ERP }) {
	const text = (value) => (value === null ? "NULL" : `'${value}'`);
	const map = Object.entries(attributes).map(([key, value]) => `${text(key)}: ${text(value)}`);
	return `(${text(trace)}, ${text(id)}, ${text(parent)}, ${text(name)}, ${kind ?? "NULL"}, TIMESTAMP ${text(start)}, TIMESTAMP ${text(start)} + INTERVAL ${seconds * 1000} MILLISECOND, ${status}, ${text(service)}, ${text(scope)}, ${text(errorType)}, CAST(MAP {${map.join(", ")}} AS MAP(VARCHAR, VARCHAR)))`;
}

// @vitest-environment node
// DuckDB loads its parquet and json add-ons in Node's own environment, not under jsdom.
// The page's questions, asked of DuckDB's Node build (the same engine version as the browser's) over a few runs and calls.
import { cpSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { NO_VALUE, OTHER, RESULT } from "./breakdown.js";
import { openDuck } from "./duck.js";

const require = createRequire(import.meta.url);
const DIST = path.dirname(require.resolve("@duckdb/duckdb-wasm/dist/duckdb-node-blocking.cjs"));

const JOB = "acme_custom.mail.jobs.draft_replies";
const OTHER_JOB = "acme_custom.orders.jobs.push_orders";
const REPLY = "acme_custom.mail.draft_reply";
const FETCH = "acme_custom.mail.fetch_message";
const RANGE = { from: "2026-12-02", to: "2026-12-04" };

let duck;
let mixed;

// The parquet and json add-ons the page ships (assets.mjs), where the Node build looks for them, so a test needs no network.
const ADD_ONS = mkdtempSync(path.join(os.tmpdir(), "traces-duckdb-"));
cpSync(path.join(import.meta.dirname, "..", "duckdb-ext", "v1.5.4"), path.join(ADD_ONS, "extensions.duckdb.org", "v1.5.4"), { recursive: true });
afterAll(() => rmSync(ADD_ONS, { recursive: true, force: true }));

// A page's DuckDB with these rows in its day files' table.
async function duckWith(rows) {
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
async function dayFile(rows) {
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

// An OTLP JSON request of one API call, as `get_live_events` gives it.
function liveCall(trace, start) {
	const nanos = (at) => String(BigInt(Date.parse(`${at.replace(" ", "T")}Z`)) * 1_000_000n);
	const end = new Date(Date.parse(`${start.replace(" ", "T")}Z`) + 1000).toISOString();
	const attribute = (key, value) => ({ key, value: { stringValue: value } });
	return {
		resourceSpans: [
			{
				resource: { attributes: [attribute("service.name", "acme")] },
				scopeSpans: [
					{
						scope: { name: "hub_core" },
						spans: [
							{
								traceId: trace,
								spanId: trace,
								name: `POST /api/method/${ORDERS}`,
								kind: 2,
								startTimeUnixNano: nanos(start),
								endTimeUnixNano: nanos(end.slice(0, 19)),
								attributes: [attribute("code.function.name", ORDERS), attribute("http.response.status_code", "200")],
								status: { code: 0 },
							},
						],
					},
				],
			},
		],
	};
}

beforeAll(async () => {

	// Run 1 (2 Dec): 3 replies, drafted twice and skipped once, and a fetch. Run 2 (3 Dec): a reply drafted, one with no
	// outcome, and a failed one. Run 3: another operation's item, with an outcome too.
	const spans = [
		run("t1", JOB, "2026-12-02 10:00:00"),
		item("t1", "i1", REPLY, "2026-12-02 10:00:01", { "acme.mail.outcome": "drafted", "acme.mail.mailbox": "box-0" }),
		item("t1", "i2", REPLY, "2026-12-02 10:00:02", { "acme.mail.outcome": "drafted", "acme.mail.mailbox": "box-1" }),
		item("t1", "i3", REPLY, "2026-12-02 10:00:03", { "acme.mail.outcome": "skipped", "acme.mail.mailbox": "box-0" }),
		item("t1", "i4", FETCH, "2026-12-02 10:00:04", { "acme.mail.mailbox": "box-0" }),
		run("t2", JOB, "2026-12-03 10:00:00"),
		item("t2", "i5", REPLY, "2026-12-03 10:00:01", { "acme.mail.outcome": "drafted" }),
		item("t2", "i6", REPLY, "2026-12-03 10:00:02", {}),
		item("t2", "i7", REPLY, "2026-12-03 10:00:03", { "error.type": "httpx.ReadTimeout" }, { failed: true }),
		run("t3", OTHER_JOB, "2026-12-03 11:00:00"),
		item("t3", "i8", "acme_custom.orders.push_order", "2026-12-03 11:00:01", { "acme.mail.outcome": "drafted" }, { operation: OTHER_JOB }),
	];
	duck = await duckWith(spans);

	// Two job runs: one the scheduler started (a CONSUMER span), one enqueued that failed, from a file older than the
	// calls (an INTERNAL span). Four API calls (SERVER spans): with an API key and an item, a guest refused with a 403,
	// an OAuth call that failed with a 503, and a Desk click on a method an app lists.
	mixed = await duckWith([
		span({ trace: "j1", operation: JOB, kind: 5, start: "2026-12-02 09:00:00", attributes: { "hub_core.job.scheduled": "true", "hub_core.job.wait_us": "210000" } }),
		span({ trace: "j2", operation: OTHER_JOB, kind: 1, start: "2026-12-03 09:00:00", status: 2, errorType: "ValidationError", attributes: { "hub_core.job.scheduled": "false", "hub_core.job.wait_us": "90000" } }),
		call("c1", "2026-12-02 10:00:00", { auth: "token", status: 200 }),
		item("c1", "c1-1", "acme_custom.orders.order", "2026-12-02 10:00:00", { "acme.orders.outcome": "created" }, { operation: ORDERS }),
		call("c2", "2026-12-03 10:00:00", { auth: "guest", method: "GET", status: 403, operation: "acme_custom.api.ping" }),
		call("c3", "2026-12-03 11:00:00", { auth: "bearer", status: 503, failed: true }),
		call("c4", "2026-12-03 12:00:00", { auth: "session", status: 200 }),
	]);
});

const ORDERS = "acme_custom.api.orders";

// Each test starts its own DuckDB, about a second, so a busy run of the whole suite gets more than the 5 s default.
describe("the spans the page holds", { timeout: 20_000 }, () => {
	const counted = async (held) => {
		const { runs, job_runs, calls } = await held.totals({ range: RANGE });
		return { runs, job_runs, calls };
	};

	it("adds a chunk's day files at once, and leaves out a file it cannot read", async () => {
		const held = await duckWith([]);
		const refused = await held.addDayFiles([
			{ day: "2026-12-02", bytes: await dayFile([run("t1", JOB, "2026-12-02 10:00:00"), item("t1", "i1", REPLY, "2026-12-02 10:00:01", {})]) },
			{ day: "2026-12-03", bytes: new TextEncoder().encode("not a Parquet file") },
			{ day: "2026-12-04", bytes: await dayFile([call("c1", "2026-12-04 10:00:00", { auth: "token", status: 200 })]) },
		]);

		expect(refused).toEqual(["2026-12-03"]);
		expect(await counted(held)).toEqual({ runs: 2, job_runs: 1, calls: 1 });
	});

	it("counts the runs again each time the spans change", async () => {
		const held = await duckWith([]);
		expect(await counted(held)).toEqual({ runs: 0, job_runs: 0, calls: 0 });

		await held.addDayFiles([{ day: "2026-12-02", bytes: await dayFile([run("t1", JOB, "2026-12-02 10:00:00")]) }]);
		expect(await counted(held)).toEqual({ runs: 1, job_runs: 1, calls: 0 });

		await held.setLive([liveCall("c9", "2026-12-03 10:00:00")]);
		expect(await counted(held)).toEqual({ runs: 2, job_runs: 1, calls: 1 });

		await held.setLive([]);
		expect(await counted(held)).toEqual({ runs: 1, job_runs: 1, calls: 0 });

		await held.clear();
		expect(await counted(held)).toEqual({ runs: 0, job_runs: 0, calls: 0 });
	});
});

describe("job runs and API calls together", () => {
	const ids = async (filters) => (await mixed.runs({ range: RANGE, ...filters })).map((row) => row.trace_id).sort();

	it("tells a call (a SERVER root span) from a job run, and says who started each and how a call answered", async () => {
		const rows = await mixed.runs({ range: RANGE }, { sort: { id: "started", desc: false } });

		expect(rows.map(({ trace_id, kind, started_by, http_method, http_status, refused, failed }) => ({ trace_id, kind, started_by, http_method, http_status, refused, failed }))).toEqual([
			{ trace_id: "j1", kind: "job", started_by: "scheduler", http_method: null, http_status: null, refused: false, failed: false },
			{ trace_id: "c1", kind: "call", started_by: "token", http_method: "POST", http_status: 200, refused: false, failed: false },
			{ trace_id: "j2", kind: "job", started_by: "enqueued", http_method: null, http_status: null, refused: false, failed: true },
			{ trace_id: "c2", kind: "call", started_by: "guest", http_method: "GET", http_status: 403, refused: true, failed: false },
			{ trace_id: "c3", kind: "call", started_by: "bearer", http_method: "POST", http_status: 503, refused: false, failed: true },
			{ trace_id: "c4", kind: "call", started_by: "session", http_method: "POST", http_status: 200, refused: false, failed: false },
		]);
		expect(rows.find((row) => row.trace_id === "c1").request_id).toBe("c1-request");
		expect(rows.find((row) => row.trace_id === "c1").wait_us).toBeNull();
	});

	it("keeps one kind", async () => {
		expect(await ids({ kind: "job" })).toEqual(["j1", "j2"]);
		expect(await ids({ kind: "call" })).toEqual(["c1", "c2", "c3", "c4"]);
		expect(await ids({ kind: "all" })).toEqual(["c1", "c2", "c3", "c4", "j1", "j2"]);
	});

	it("keeps who started a run or a call: an enqueued job is never a call", async () => {
		expect(await ids({ startedBy: "scheduler" })).toEqual(["j1"]);
		expect(await ids({ startedBy: "enqueued" })).toEqual(["j2"]);
		expect(await ids({ startedBy: "api_key" })).toEqual(["c1"]);
		expect(await ids({ startedBy: "oauth" })).toEqual(["c3"]);
		expect(await ids({ startedBy: "guest" })).toEqual(["c2"]);
		expect(await ids({ startedBy: "session" })).toEqual(["c4"]);
	});

	it("keeps the operations picked, of either kind", async () => {
		expect(await ids({ operations: [JOB, ORDERS] })).toEqual(["c1", "c3", "c4", "j1"]);
	});

	it("counts runs and calls apart: a 4xx is refused, not failed, and the wait is the jobs' only", async () => {
		const totals = await mixed.totals({ range: RANGE });

		expect(totals).toMatchObject({
			runs: 6,
			job_runs: 2,
			calls: 4,
			failed: 2,
			failed_runs: 1,
			failed_calls: 1,
			refused: 1,
			operations: 4,
			job_operations: 2,
			call_operations: 2,
			failing_operations: 2,
			wait_max: 210000,
		});
	});

	it("counts job runs, calls and failures a day", async () => {
		expect(await mixed.perPeriod({ range: RANGE }, "day")).toEqual([
			{ period: "2026-12-02", jobs: 1, calls: 1, failed: 0, duration_p95: 1 },
			{ period: "2026-12-03", jobs: 0, calls: 2, failed: 2, duration_p95: 1 },
			{ period: "2026-12-04", jobs: 0, calls: 0, failed: 0, duration_p95: 0 },
		]);
	});

	it("lists the operations of both kinds", async () => {
		expect((await mixed.options(RANGE)).operations).toEqual(["acme_custom.api.orders", "acme_custom.api.ping", JOB, OTHER_JOB]);
	});
});

describe("the items of an operation", () => {
	it("lists the operations that have items", async () => {
		expect((await duck.options(RANGE)).itemOperations).toEqual([JOB, OTHER_JOB]);
	});

	it("lists the operation's item names and the fields of each, with how many items have it, its values and the most common", async () => {
		const found = await duck.itemFields({ range: RANGE }, JOB);

		expect(found.kinds).toEqual([
			{ item: REPLY, items: 6 },
			{ item: FETCH, items: 1 },
		]);
		expect(found.fields).toEqual([
			{ item: REPLY, field: "acme.mail.outcome", items: 4, values: 2, samples: ["drafted", "skipped"] },
			{ item: REPLY, field: "acme.mail.mailbox", items: 3, values: 2, samples: ["box-0", "box-1"] },
			{ item: REPLY, field: "error.type", items: 1, values: 1, samples: ["httpx.ReadTimeout"] },
			{ item: FETCH, field: "acme.mail.mailbox", items: 1, values: 1, samples: ["box-0"] },
		]);
	});

	it("counts one item name's items a day by a field's value, with (no value) and a day with none", async () => {
		const shown = await duck.itemsPerPeriod({ range: RANGE }, "day", { operation: JOB, item: REPLY, field: "acme.mail.outcome" });

		expect(shown.rows).toEqual([
			{ period: "2026-12-02", bucket: "drafted", n: 2 },
			{ period: "2026-12-02", bucket: "skipped", n: 1 },
			{ period: "2026-12-03", bucket: NO_VALUE, n: 2 },
			{ period: "2026-12-03", bucket: "drafted", n: 1 },
			{ period: "2026-12-04", bucket: null, n: null },
		]);
		expect(shown.values).toBe(2);
		expect(shown.top).toEqual(["drafted", "skipped"]);
	});

	it("counts by the item's result across every item name", async () => {
		const shown = await duck.itemsPerPeriod({ range: RANGE }, "day", { operation: JOB, item: null, field: RESULT });

		expect(shown.rows.filter((row) => row.bucket)).toEqual([
			{ period: "2026-12-02", bucket: "ok", n: 4 },
			{ period: "2026-12-03", bucket: "failed", n: 1 },
			{ period: "2026-12-03", bucket: "ok", n: 2 },
		]);
	});

	it("keeps the runs that have an item in a bucket", async () => {
		const runsWith = async (bucket, top = []) =>
			(await duck.runs({ range: RANGE, itemMatch: { operation: JOB, item: REPLY, field: "acme.mail.outcome", bucket, top } })).map((row) => row.trace_id).sort();

		expect(await runsWith("skipped")).toEqual(["t1"]);
		expect(await runsWith(NO_VALUE)).toEqual(["t2"]);
		expect(await runsWith(OTHER, ["drafted"])).toEqual(["t1"]);
	});
});

// A run's own span: a day file names it by its operation (traces/parquet.py).
function run(trace, operation, start) {
	return span({ trace, operation, start });
}

// An item span: its operation is its run's.
function item(trace, id, name, start, attributes, { failed = false, operation = JOB } = {}) {
	return span({ trace, id, parent: trace, name, kind: 1, start, attributes, status: failed ? 2 : 0, operation });
}

// An API call's span, as traces/convert.py writes it: SERVER kind, OpenTelemetry's HTTP attributes, and an error only
// on a 5xx.
function call(trace, start, { auth, status, method = "POST", failed = false, operation = ORDERS }) {
	return span({
		trace,
		operation,
		name: `${method} /api/method/${operation}`,
		kind: 2,
		start,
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

const SPAN_COLUMNS = "trace_id, span_id, parent_span_id, name, kind, start_time, end_time, status_code, operation, error_type, attributes";

function span({ trace, id = trace, parent = null, name = null, kind = null, start, attributes = {}, status = 0, operation, errorType = null }) {
	const text = (value) => (value === null ? "NULL" : `'${value}'`);
	const map = Object.entries(attributes).map(([key, value]) => `${text(key)}: ${text(value)}`);
	return `(${text(trace)}, ${text(id)}, ${text(parent)}, ${text(name ?? operation)}, ${kind ?? "NULL"}, TIMESTAMP ${text(start)}, TIMESTAMP ${text(start)} + INTERVAL 1 SECOND, ${status}, ${text(operation)}, ${text(errorType)}, CAST(MAP {${map.join(", ")}} AS MAP(VARCHAR, VARCHAR)))`;
}

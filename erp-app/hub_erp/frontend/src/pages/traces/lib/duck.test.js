// The page's questions about items, asked of DuckDB's Node build (the same engine version as the browser's) over a few runs.
import { createRequire } from "node:module";
import path from "node:path";
import { beforeAll, describe, expect, it } from "vitest";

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

beforeAll(async () => {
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
	duck = await openDuck(db, conn);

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
	await conn.query(`INSERT INTO day_spans (trace_id, span_id, parent_span_id, name, start_time, end_time, status_code, operation, attributes) VALUES ${spans.join(", ")}`);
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
	return span({ trace, id: trace, parent: null, name: operation, start, attributes: {}, status: 0, operation });
}

// An item span: its operation is its run's.
function item(trace, id, name, start, attributes, { failed = false, operation = JOB } = {}) {
	return span({ trace, id, parent: trace, name, start, attributes, status: failed ? 2 : 0, operation });
}

function span({ trace, id, parent, name, start, attributes, status, operation }) {
	const text = (value) => (value === null ? "NULL" : `'${value}'`);
	const map = Object.entries(attributes).map(([key, value]) => `${text(key)}: ${text(value)}`);
	return `(${text(trace)}, ${text(id)}, ${text(parent)}, ${text(name)}, TIMESTAMP ${text(start)}, TIMESTAMP ${text(start)} + INTERVAL 1 SECOND, ${status}, ${text(operation)}, CAST(MAP {${map.join(", ")}} AS MAP(VARCHAR, VARCHAR)))`;
}

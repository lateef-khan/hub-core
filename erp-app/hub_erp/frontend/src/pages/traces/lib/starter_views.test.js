// @vitest-environment node
// The starter views (lib/starter_views.js), run by Perspective's own DuckDB server (lib/perspective.js) on the page's DuckDB
// over a few runs, calls and items. The numbers are worked by hand: DuckDB's `quantile_cont` takes the value at
// 0.95 × (n − 1) in the sorted list, between its two neighbours.
import * as perspective from "@perspective-dev/client";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { connect } from "./perspective.js";
import { ERP_ROWS, ITEM_FIELDS, daySql, erpViews, fixedViews, itemViews, weekSql } from "./starter_views.js";
import { JOB, ORDERS, OTHER_JOB, REPLY, call, duckWith, item, run, span } from "./test-duck.js";

const PUSH = "acme_custom.orders.push_order";

let duck;
let served;

beforeAll(async () => {
	// Three job runs, of 1, 3 and 2 s, that waited 0.2, 0.4 and 0.6 s; the one of 3 s failed. Three calls of 1 s; the
	// second failed with a 503. The first run's replies were drafted twice and not needed once; the third's drafted once.
	// All are the ERP's, of the service `acme`.
	duck = await duckWith([
		run("j1", JOB, "2026-12-02 09:00:00", { kind: 5, seconds: 1, attributes: { "hub_core.job.wait_us": "200000" } }),
		item("j1", "r1", REPLY, "2026-12-02 09:00:00", { "acme.mail.outcome": "drafted", "acme.mail.message": "m-1" }),
		item("j1", "r2", REPLY, "2026-12-02 09:00:00", { "acme.mail.outcome": "drafted", "acme.mail.message": "m-2" }),
		item("j1", "r3", REPLY, "2026-12-02 09:00:00", { "acme.mail.outcome": "no_reply_needed", "acme.mail.message": "m-3" }),
		run("j2", OTHER_JOB, "2026-12-03 09:00:00", { kind: 5, seconds: 3, status: 2, attributes: { "hub_core.job.wait_us": "400000" } }),
		run("j3", JOB, "2026-12-03 10:00:00", { kind: 5, seconds: 2, attributes: { "hub_core.job.wait_us": "600000" } }),
		item("j3", "r4", REPLY, "2026-12-03 10:00:00", { "acme.mail.outcome": "drafted", "acme.mail.message": "m-4" }),
		call("c1", "2026-12-02 10:00:00", { auth: "token", status: 200 }),
		call("c2", "2026-12-03 11:00:00", { auth: "token", status: 503, failed: true }),
		call("c3", "2026-12-04 10:00:00", { auth: "token", status: 200 }),
	]);
	await duck.freshRuns();
	served = await connect(perspective.wasmModule, duck);
});

afterAll(() => served?.close());

// The rows of a starter view: only its view part goes to Perspective's server; the viewer's own fields (plugin) stay out.
async function rowsOf({ table, plugin, ...config }) {
	const view = await (await served.client.open_table(table)).view(config);
	try {
		return rounded(await view.to_json());
	} finally {
		await view.delete();
	}
}

// Each number to 6 places, so a sum of floats such as 0.4 + 0.18 compares with 0.58.
function rounded(rows) {
	const round = (value) => (typeof value === "number" ? Math.round(value * 1e6) / 1e6 : value);
	return rows.map((row) => Object.fromEntries(Object.entries(row).map(([key, value]) => [key, round(value)])));
}

const fixed = (id) => fixedViews().find((view) => view.id === id).config;
const erp = (id) => erpViews().find((view) => view.id === id).config;

describe("the fixed starter views", () => {
	it("Summary: count, failed and the 95th percentile of the duration, in all, by service and by span kind", async () => {
		expect(await rowsOf(fixed("summary"))).toEqual([
			{ __ROW_PATH__: [], Traces: 6, Failures: 2, "Duration (s)": 2.75 },
			{ __ROW_PATH__: ["acme"], Traces: 6, Failures: 2, "Duration (s)": 2.75 },
			{ __ROW_PATH__: ["acme", "Consumer"], Traces: 3, Failures: 1, "Duration (s)": 2.9 },
			{ __ROW_PATH__: ["acme", "Server"], Traces: 3, Failures: 1, "Duration (s)": 1 },
		]);
	});

	it("Traces a week: the traces of each week, by service", async () => {
		expect(await rowsOf(fixed("traces-a-week"))).toEqual([
			{ __ROW_PATH__: [], "acme|Traces": 6 },
			{ __ROW_PATH__: ["2026-11-30"], "acme|Traces": 6 },
		]);
	});

	it("By operation: the operations, the most traces first", async () => {
		const rows = await rowsOf(fixed("by-operation"));

		expect(rows.map((row) => [row.__ROW_PATH__[0] ?? "all", row.Traces, row.Failures, row["Duration (s)"]])).toEqual([
			["all", 6, 2, 2.75],
			[ORDERS, 3, 1, 1],
			[JOB, 2, 0, 1.95],
			[OTHER_JOB, 1, 1, 3],
		]);
	});

	it("Failures a day: the failed traces of each day, by service", async () => {
		expect(await rowsOf(fixed("failures-a-day"))).toEqual([
			{ __ROW_PATH__: [], "acme|Traces": 2 },
			{ __ROW_PATH__: ["2026-12-03"], "acme|Traces": 2 },
		]);
	});

	it("Trace list: every trace, newest first, with its trace id for the drawer", async () => {
		const rows = await rowsOf(fixed("trace-list"));

		expect(rows.map((row) => row["Trace ID"])).toEqual(["c3", "c2", "j3", "j2", "c1", "j1"]);
		expect(rows[3]).toMatchObject({
			Service: "acme",
			Kind: "Consumer",
			Operation: OTHER_JOB,
			Failed: true,
			"Duration (s)": 3,
			"Child spans": 0,
		});
	});
});

describe("the ERP's views", () => {
	it("are listed, as ERP rows are loaded", async () => {
		expect(await duck.rows(ERP_ROWS)).toEqual([{ erp: true }]);
	});

	it("Summary by ERP kind: count, failed, the 95th percentile of the duration and of the jobs' wait", async () => {
		expect(await rowsOf(erp("erp-summary"))).toEqual([
			{ __ROW_PATH__: [], Traces: 6, Failures: 2, "Duration (s)": 2.75, "Wait (s)": 0.58 },
			{ __ROW_PATH__: ["API call"], Traces: 3, Failures: 1, "Duration (s)": 1, "Wait (s)": null },
			{ __ROW_PATH__: ["Job run"], Traces: 3, Failures: 1, "Duration (s)": 2.9, "Wait (s)": 0.58 },
		]);
	});

	it("Job wait: the job runs of each operation, the longest wait first", async () => {
		expect(await rowsOf(erp("job-wait"))).toEqual([
			{ __ROW_PATH__: [], Traces: 3, "Wait (s)": 0.58 },
			{ __ROW_PATH__: [JOB], Traces: 2, "Wait (s)": 0.58 },
			{ __ROW_PATH__: [OTHER_JOB], Traces: 1, "Wait (s)": 0.4 },
		]);
	});

	it("Started by: the runs and calls by who started them", async () => {
		expect(await rowsOf(erp("started-by"))).toEqual([
			{ __ROW_PATH__: [], Traces: 6, Failures: 2 },
			{ __ROW_PATH__: ["API call"], Traces: 3, Failures: 1 },
			{ __ROW_PATH__: ["API call", "API key"], Traces: 3, Failures: 1 },
			{ __ROW_PATH__: ["Job run"], Traces: 3, Failures: 1 },
			{ __ROW_PATH__: ["Job run", "Enqueued"], Traces: 3, Failures: 1 },
		]);
	});
});

describe("the views with spans of another system loaded", () => {
	let both;
	let bothServed;
	let outside;

	// One ERP job run of 2 s that waited 0.5 s, and one span of a shop's worker, of 1 s, whose parent is in another system.
	beforeAll(async () => {
		const shop = span({ trace: "o1", parent: "remote", name: "orders process", kind: 5, start: "2026-12-03 09:00:00", service: "order-worker", scope: "io.opentelemetry.rabbitmq" });
		both = await duckWith([run("j1", JOB, "2026-12-03 10:00:00", { kind: 5, seconds: 2, attributes: { "hub_core.job.wait_us": "500000" } }), shop]);
		outside = await duckWith([shop]);
		await both.freshRuns();
		bothServed = await connect(perspective.wasmModule, both);
	});

	afterAll(() => bothServed?.close());

	const rowsOfBoth = async ({ table, plugin, ...config }) => {
		const view = await (await bothServed.client.open_table(table)).view(config);
		try {
			return rounded(await view.to_json());
		} finally {
			await view.delete();
		}
	};

	it("lists no ERP view when no ERP row is loaded", async () => {
		expect(await outside.rows(ERP_ROWS)).toEqual([{ erp: false }]);
	});

	it("counts every trace in the Summary, by its service and span kind", async () => {
		expect(await rowsOfBoth(fixed("summary"))).toEqual([
			{ __ROW_PATH__: [], Traces: 2, Failures: 0, "Duration (s)": 1.95 },
			{ __ROW_PATH__: ["acme"], Traces: 1, Failures: 0, "Duration (s)": 2 },
			{ __ROW_PATH__: ["acme", "Consumer"], Traces: 1, Failures: 0, "Duration (s)": 2 },
			{ __ROW_PATH__: ["order-worker"], Traces: 1, Failures: 0, "Duration (s)": 1 },
			{ __ROW_PATH__: ["order-worker", "Consumer"], Traces: 1, Failures: 0, "Duration (s)": 1 },
		]);
	});

	it("keeps the other system's span out of the ERP's views", async () => {
		expect(await rowsOfBoth(erp("erp-summary"))).toEqual([
			{ __ROW_PATH__: [], Traces: 1, Failures: 0, "Duration (s)": 2, "Wait (s)": 0.5 },
			{ __ROW_PATH__: ["Job run"], Traces: 1, Failures: 0, "Duration (s)": 2, "Wait (s)": 0.5 },
		]);
	});
});

describe("the item views", () => {
	it("finds each item name's fields in the loaded items, with how many items have each and how many values", async () => {
		expect(await duck.rows(ITEM_FIELDS)).toEqual([
			{ item: REPLY, field: "acme.mail.message", items: 4, values: 4 },
			{ item: REPLY, field: "acme.mail.outcome", items: 4, values: 2 },
		]);
	});

	it("makes a view for each field worth counting by, named as a person reads it", () => {
		const views = itemViews([
			{ item: REPLY, field: "acme.mail.outcome", items: 40, values: 2 },
			{ item: REPLY, field: "acme.mail.message", items: 40, values: 40 },
			{ item: REPLY, field: "acme.mail.subject", items: 400, values: 30 },
			{ item: "acme_custom.orders.push_order", field: "error.type", items: 7, values: 3 },
			{ item: "acme_custom.orders.push_order", field: "acme.orders.channel", items: 7, values: 1 },
		]);

		expect(views.map((view) => [view.id, view.name])).toEqual([
			[`item:${REPLY}:acme.mail.outcome`, "Draft reply by mail outcome"],
			["item:acme_custom.orders.push_order:error.type", "Push order by error type"],
		]);
	});

	it("counts an item name's items a day by the field's value, in words", async () => {
		const [outcome] = itemViews(await duck.rows(ITEM_FIELDS));

		expect(await rowsOf(outcome.config)).toEqual([
			{ __ROW_PATH__: [], "Drafted|Child spans": 3, "No reply needed|Child spans": 1 },
			{ __ROW_PATH__: ["2026-12-02"], "Drafted|Child spans": 2, "No reply needed|Child spans": 1 },
			{ __ROW_PATH__: ["2026-12-03"], "Drafted|Child spans": 1, "No reply needed|Child spans": null },
		]);
	});
});

describe("an item view by a field named as a column of the items", () => {
	let failures;
	let failuresServed;

	// Three push orders failed: two timed out, one was refused.
	beforeAll(async () => {
		failures = await duckWith([
			run("p1", OTHER_JOB, "2026-12-02 09:00:00", { kind: 5, status: 2 }),
			item("p1", "o1", PUSH, "2026-12-02 09:00:00", { "error.type": "timed_out" }, { failed: true }),
			item("p1", "o2", PUSH, "2026-12-02 09:00:00", { "error.type": "timed_out" }, { failed: true }),
			item("p1", "o3", PUSH, "2026-12-02 09:00:00", { "error.type": "refused" }, { failed: true }),
		]);
		await failures.freshRuns();
		failuresServed = await connect(perspective.wasmModule, failures);
	});

	afterAll(() => failuresServed?.close());

	it("counts the items by error type, from the attributes", async () => {
		const [byError] = itemViews(await failures.rows(ITEM_FIELDS));
		const { table, plugin, ...config } = byError.config;
		const view = await (await failuresServed.client.open_table(table)).view(config);
		try {
			expect(byError.name).toBe("Push order by error type");
			expect(await view.to_json()).toEqual([
				{ __ROW_PATH__: [], "Refused|Child spans": 1, "Timed out|Child spans": 2 },
				{ __ROW_PATH__: ["2026-12-02"], "Refused|Child spans": 1, "Timed out|Child spans": 2 },
			]);
		} finally {
			await view.delete();
		}
	});
});

describe("the weeks and days the views group by", () => {
	let edges;
	let edgesServed;

	// 2026-11-29 and 2026-12-06 are Sundays, 2026-11-30 and 2026-12-07 Mondays (UTC).
	beforeAll(async () => {
		edges = await duckWith([
			run("w1", JOB, "2026-11-29 23:59:59", { kind: 5 }),
			run("w2", JOB, "2026-11-30 00:00:00", { kind: 5 }),
			run("w3", JOB, "2026-12-06 23:59:59", { kind: 5 }),
			run("w4", JOB, "2026-12-07 00:00:00", { kind: 5 }),
		]);
		await edges.freshRuns();
		edgesServed = await connect(perspective.wasmModule, edges);
	});

	afterAll(() => edgesServed?.close());

	it("a week starts on Monday, UTC, and is named by that day", async () => {
		const sql = `SELECT ${weekSql('"start_time"')} AS week, ${daySql('"start_time"')} AS day FROM runs ORDER BY start_time`;

		expect(await edges.rows(sql)).toEqual([
			{ week: "2026-11-23", day: "2026-11-29" },
			{ week: "2026-11-30", day: "2026-11-30" },
			{ week: "2026-11-30", day: "2026-12-06" },
			{ week: "2026-12-07", day: "2026-12-07" },
		]);
	});

	it("Traces a week puts a Sunday in the week before it and a Monday in its own", async () => {
		const { table, plugin, ...config } = fixed("traces-a-week");
		const view = await (await edgesServed.client.open_table(table)).view(config);
		try {
			expect(await view.to_json()).toEqual([
				{ __ROW_PATH__: [], "acme|Traces": 4 },
				{ __ROW_PATH__: ["2026-11-23"], "acme|Traces": 1 },
				{ __ROW_PATH__: ["2026-11-30"], "acme|Traces": 2 },
				{ __ROW_PATH__: ["2026-12-07"], "acme|Traces": 1 },
			]);
		} finally {
			await view.delete();
		}
	});
});

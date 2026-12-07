// @vitest-environment node
// The starter views (lib/starter_views.js), run by Perspective's own DuckDB server (lib/perspective.js) on the page's DuckDB
// over a few runs, calls and items. The numbers are worked by hand: DuckDB's `quantile_cont` takes the value at
// 0.95 × (n − 1) in the sorted list, between its two neighbours.
import * as perspective from "@perspective-dev/client";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { connect } from "./perspective.js";
import { ITEM_FIELDS, fixedViews, itemViews } from "./starter_views.js";
import { JOB, ORDERS, OTHER_JOB, REPLY, call, duckWith, item, run } from "./test-duck.js";

let duck;
let served;

beforeAll(async () => {
	// Three job runs, of 1, 3 and 2 s, that waited 0.2, 0.4 and 0.6 s; the one of 3 s failed. Three calls of 1 s; the
	// second failed with a 503. The first run's replies were drafted twice and skipped once; the third's drafted once.
	duck = await duckWith([
		run("j1", JOB, "2026-12-02 09:00:00", { kind: 5, seconds: 1, attributes: { "hub_core.job.wait_us": "200000" } }),
		item("j1", "r1", REPLY, "2026-12-02 09:00:00", { "acme.mail.outcome": "drafted", "acme.mail.message": "m-1" }),
		item("j1", "r2", REPLY, "2026-12-02 09:00:00", { "acme.mail.outcome": "drafted", "acme.mail.message": "m-2" }),
		item("j1", "r3", REPLY, "2026-12-02 09:00:00", { "acme.mail.outcome": "skipped", "acme.mail.message": "m-3" }),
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
const day = (text) => Date.parse(`${text}T00:00:00Z`);

describe("the fixed starter views", () => {
	it("Summary: count, failed, the 95th percentile of the duration and of the wait, in all and by kind", async () => {
		expect(await rowsOf(fixed("summary"))).toEqual([
			{ __ROW_PATH__: [], "Runs and calls": 6, Failed: 2, "Duration (s)": 2.75, "Wait (s)": 0.58 },
			{ __ROW_PATH__: ["call"], "Runs and calls": 3, Failed: 1, "Duration (s)": 1, "Wait (s)": null },
			{ __ROW_PATH__: ["job"], "Runs and calls": 3, Failed: 1, "Duration (s)": 2.9, "Wait (s)": 0.58 },
		]);
	});

	it("Runs a week: the runs and calls of each week, by kind", async () => {
		expect(await rowsOf(fixed("runs-a-week"))).toEqual([
			{ __ROW_PATH__: [], "call|Runs and calls": 3, "job|Runs and calls": 3 },
			{ __ROW_PATH__: [day("2026-11-30")], "call|Runs and calls": 3, "job|Runs and calls": 3 },
		]);
	});

	it("By operation: the operations, the most runs first", async () => {
		const rows = await rowsOf(fixed("by-operation"));

		expect(rows.map((row) => [row.__ROW_PATH__[0] ?? "all", row["Runs and calls"], row.Failed, row["Duration (s)"]])).toEqual([
			["all", 6, 2, 2.75],
			[ORDERS, 3, 1, 1],
			[JOB, 2, 0, 1.95],
			[OTHER_JOB, 1, 1, 3],
		]);
	});

	it("Failures a day: the failed runs and calls of each day, by kind", async () => {
		expect(await rowsOf(fixed("failures-a-day"))).toEqual([
			{ __ROW_PATH__: [], "call|Runs and calls": 1, "job|Runs and calls": 1 },
			{ __ROW_PATH__: [day("2026-12-03")], "call|Runs and calls": 1, "job|Runs and calls": 1 },
		]);
	});

	it("Run list: every run and call, newest first, with its trace id for the drawer", async () => {
		const rows = await rowsOf(fixed("run-list"));

		expect(rows.map((row) => row.trace_id)).toEqual(["c3", "c2", "j3", "j2", "c1", "j1"]);
		expect(rows[3]).toMatchObject({ kind: "job", operation: OTHER_JOB, failed: true, "Duration (s)": 3, "Wait (s)": 0.4, items: 0 });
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

	it("counts an item name's items a day by the field's value", async () => {
		const [outcome] = itemViews(await duck.rows(ITEM_FIELDS));

		expect(await rowsOf(outcome.config)).toEqual([
			{ __ROW_PATH__: [], "drafted|Items": 3, "skipped|Items": 1 },
			{ __ROW_PATH__: [day("2026-12-02")], "drafted|Items": 2, "skipped|Items": 1 },
			{ __ROW_PATH__: [day("2026-12-03")], "drafted|Items": 1, "skipped|Items": null },
		]);
	});
});

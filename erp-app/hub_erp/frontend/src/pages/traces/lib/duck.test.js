// @vitest-environment node
// The tables the page holds (lib/duck.js), on DuckDB's Node build over a few runs and calls.
import { beforeAll, describe, expect, it } from "vitest";

import { JOB, ORDERS, OTHER_JOB, REPLY, call, dayFile, duckWith, item, liveCall, run, span } from "./test-duck.js";

const RANGE = { from: "2026-12-02", to: "2026-12-04" };

let mixed;

beforeAll(async () => {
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

const counted = async (held) => {
	const [row] = await held.rows(`
		SELECT count(*)::DOUBLE AS runs, count(*) FILTER (WHERE kind = 'job')::DOUBLE AS job_runs, count(*) FILTER (WHERE kind = 'call')::DOUBLE AS calls
		FROM runs`);
	return row;
};

// Each test starts its own DuckDB, about a second, so a busy run of the whole suite gets more than the 5 s default.
describe("the spans the page holds", { timeout: 20_000 }, () => {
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

	it("keeps the runs and calls that start in the range, with their items", async () => {
		const held = await duckWith([]);
		await held.clear(RANGE);
		await held.addDayFiles([
			{
				day: "2026-12-04",
				bytes: await dayFile([
					run("t1", JOB, "2026-12-04 23:59:59"),
					item("t1", "i1", REPLY, "2026-12-05 00:00:01", { "acme.mail.outcome": "drafted" }),
				]),
			},
		]);
		await held.setLive([liveCall("c9", "2026-12-05 10:00:00")]);

		expect(await counted(held)).toEqual({ runs: 1, job_runs: 1, calls: 0 });
		expect(await held.rows("SELECT trace_id, item, attributes FROM items")).toEqual([
			{ trace_id: "t1", item: REPLY, attributes: '{"acme.mail.outcome":"drafted"}' },
		]);
	});
});

describe("job runs and API calls together", () => {
	it("tells a call (a SERVER root span) from a job run, and says who started each and how a call answered", async () => {
		const rows = await mixed.rows("SELECT * FROM runs ORDER BY start_time");

		expect(rows.map(({ trace_id, kind, started_by, http_method, http_status, refused, failed }) => ({ trace_id, kind, started_by, http_method, http_status, refused, failed }))).toEqual([
			{ trace_id: "j1", kind: "job", started_by: "scheduler", http_method: null, http_status: null, refused: false, failed: false },
			{ trace_id: "c1", kind: "call", started_by: "token", http_method: "POST", http_status: 200, refused: false, failed: false },
			{ trace_id: "j2", kind: "job", started_by: "enqueued", http_method: null, http_status: null, refused: false, failed: true },
			{ trace_id: "c2", kind: "call", started_by: "guest", http_method: "GET", http_status: 403, refused: true, failed: false },
			{ trace_id: "c3", kind: "call", started_by: "bearer", http_method: "POST", http_status: 503, refused: false, failed: true },
			{ trace_id: "c4", kind: "call", started_by: "session", http_method: "POST", http_status: 200, refused: false, failed: false },
		]);
	});

	it("gives the drawer a call's row and its spans, oldest first", async () => {
		const { run: row, spans } = await mixed.run("c1");

		expect(row).toMatchObject({ trace_id: "c1", kind: "call", request_id: "c1-request", wait_us: null, duration_us: 1e6, items: 1 });
		expect(row.started).toBe(Date.parse("2026-12-02T10:00:00Z"));
		expect(spans.map((one) => [one.span_id, one.attributes["acme.orders.outcome"] ?? null])).toEqual([
			["c1", null],
			["c1-1", "created"],
		]);
	});

	it("gives no row for a run it does not hold", async () => {
		expect(await mixed.run("gone")).toEqual({ run: null, spans: [] });
	});
});

// @vitest-environment node
// The tables the page holds (lib/duck.js), on DuckDB's Node build over a few ERP runs and calls and a few spans of other
// systems.
import { beforeAll, describe, expect, it } from "vitest";

import { errorLogId } from "./runs.js";
import { JOB, ORDERS, OTHER_JOB, REPLY, call, dayFile, duckWith, item, liveCall, request, run, span } from "./test-duck.js";

const RANGE = { from: "2026-12-02", to: "2026-12-04" };

let mixed;

beforeAll(async () => {
	// Two job runs: one the scheduler started, one enqueued that failed. Four API calls (SERVER spans): with an API key and
	// an item, a guest refused with a 403, an OAuth call that failed with a 503, and a Desk click on a method an app lists.
	mixed = await duckWith([
		run("j1", JOB, "2026-12-02 09:00:00", { kind: 5, attributes: { "hub_core.job.scheduled": "true", "hub_core.job.wait_us": "210000" } }),
		run("j2", OTHER_JOB, "2026-12-03 09:00:00", { kind: 5, status: 2, errorType: "ValidationError", attributes: { "hub_core.job.scheduled": "false", "hub_core.job.wait_us": "90000" } }),
		call("c1", "2026-12-02 10:00:00", { auth: "token", status: 200 }),
		item("c1", "c1-1", "acme_custom.orders.order", "2026-12-02 10:00:00", { "acme.orders.outcome": "created" }),
		call("c2", "2026-12-03 10:00:00", { auth: "guest", method: "GET", status: 403, operation: "acme_custom.api.ping" }),
		call("c3", "2026-12-03 11:00:00", { auth: "bearer", status: 503, failed: true }),
		call("c4", "2026-12-03 12:00:00", { auth: "session", status: 200 }),
	]);
});

const counted = async (held) => {
	const [row] = await held.rows(`
		SELECT count(*)::DOUBLE AS runs, count(*) FILTER (WHERE erp_kind = 'job')::DOUBLE AS job_runs, count(*) FILTER (WHERE erp_kind = 'call')::DOUBLE AS calls
		FROM runs`);
	return row;
};

const pick = (row, keys) => Object.fromEntries(keys.map((key) => [key, row[key]]));

// Each test starts its own DuckDB, about a second, so a busy run of the whole suite gets more than the 5 s default.
describe("the spans the page holds", { timeout: 20_000 }, () => {
	it("adds a chunk's day files at once, and leaves out a file it cannot read", async () => {
		const held = await duckWith([]);
		const refused = await held.addDayFiles([
			{ day: "2026-12-02", bytes: await dayFile([run("t1", JOB, "2026-12-02 10:00:00", { kind: 5 }), item("t1", "i1", REPLY, "2026-12-02 10:00:01", {})]) },
			{ day: "2026-12-03", bytes: new TextEncoder().encode("not a Parquet file") },
			{ day: "2026-12-04", bytes: await dayFile([call("c1", "2026-12-04 10:00:00", { auth: "token", status: 200 })]) },
		]);

		expect(refused).toEqual(["2026-12-03"]);
		expect(await counted(held)).toEqual({ runs: 2, job_runs: 1, calls: 1 });
	});

	it("counts the runs again each time the spans change", async () => {
		const held = await duckWith([]);
		expect(await counted(held)).toEqual({ runs: 0, job_runs: 0, calls: 0 });

		await held.addDayFiles([{ day: "2026-12-02", bytes: await dayFile([run("t1", JOB, "2026-12-02 10:00:00", { kind: 5 })]) }]);
		expect(await counted(held)).toEqual({ runs: 1, job_runs: 1, calls: 0 });

		await held.setLive([liveCall("c9", "2026-12-03 10:00:00")]);
		expect(await counted(held)).toEqual({ runs: 2, job_runs: 1, calls: 1 });

		await held.setLive([]);
		expect(await counted(held)).toEqual({ runs: 1, job_runs: 1, calls: 0 });

		await held.clear();
		expect(await counted(held)).toEqual({ runs: 0, job_runs: 0, calls: 0 });
	});

	it("keeps the runs and calls that start in the range, with their child spans", async () => {
		const held = await duckWith([]);
		await held.clear(RANGE);
		await held.addDayFiles([
			{
				day: "2026-12-04",
				bytes: await dayFile([
					run("t1", JOB, "2026-12-04 23:59:59", { kind: 5 }),
					item("t1", "i1", REPLY, "2026-12-05 00:00:01", { "acme.mail.outcome": "drafted" }),
				]),
			},
		]);
		await held.setLive([liveCall("c9", "2026-12-05 10:00:00")]);

		expect(await counted(held)).toEqual({ runs: 1, job_runs: 1, calls: 0 });
		expect(await held.rows("SELECT trace_id, operation, item, attributes FROM items")).toEqual([
			{ trace_id: "t1", operation: JOB, item: REPLY, attributes: '{"acme.mail.outcome":"drafted"}' },
		]);
		expect(await held.rows("SELECT trace_id FROM range_spans ORDER BY start_time")).toEqual([{ trace_id: "t1" }]);
	});
});

describe("job runs and API calls together", () => {
	it("tells an ERP call (a SERVER span) from a job run, and says who started each and how a call answered", async () => {
		const rows = await mixed.rows("SELECT * FROM runs ORDER BY start_time");

		expect(rows.map((row) => pick(row, ["trace_id", "kind", "erp_kind", "started_by", "http_method", "http_status", "refused", "failed"]))).toEqual([
			{ trace_id: "j1", kind: 5, erp_kind: "job", started_by: "scheduler", http_method: null, http_status: null, refused: false, failed: false },
			{ trace_id: "c1", kind: 2, erp_kind: "call", started_by: "token", http_method: "POST", http_status: 200, refused: false, failed: false },
			{ trace_id: "j2", kind: 5, erp_kind: "job", started_by: "enqueued", http_method: null, http_status: null, refused: false, failed: true },
			{ trace_id: "c2", kind: 2, erp_kind: "call", started_by: "guest", http_method: "GET", http_status: 403, refused: true, failed: false },
			{ trace_id: "c3", kind: 2, erp_kind: "call", started_by: "bearer", http_method: "POST", http_status: 503, refused: false, failed: true },
			{ trace_id: "c4", kind: 2, erp_kind: "call", started_by: "session", http_method: "POST", http_status: 200, refused: false, failed: false },
		]);
	});

	it("gives the drawer a call's row and its spans, oldest first", async () => {
		const { run: row, spans } = await mixed.run("c1");

		expect(row).toMatchObject({ trace_id: "c1", kind: 2, erp_kind: "call", operation: ORDERS, request_id: "c1-request", wait_us: null, duration_us: 1e6, items: 1 });
		expect(row.started).toBe(Date.parse("2026-12-02T10:00:00Z"));
		expect(spans.map((one) => [one.span_id, one.attributes["acme.orders.outcome"] ?? null])).toEqual([
			["c1", null],
			["c1-1", "created"],
		]);
	});

	it("gives no row for a trace it does not hold", async () => {
		expect(await mixed.run("gone")).toEqual({ run: null, spans: [] });
	});
});

describe("spans another system sent", { timeout: 20_000 }, () => {
	const REMOTE = "4bf92f3577b34da6a3ce929d0e0e4736";
	const FAILED = "cccccccccccccccccccccccccccccccc";

	it("shows a trace whose first span has its parent in another system, with its child spans", async () => {
		const held = await duckWith([
			span({ trace: REMOTE, id: "b7ad6b7169203331", parent: "00f067aa0ba902b7", name: "orders process", kind: 5, start: "2026-12-03 09:00:00", service: "order-worker", scope: "io.opentelemetry.rabbitmq" }),
			span({ trace: REMOTE, id: "c8be7c827a314442", parent: "b7ad6b7169203331", name: "orders insert", kind: 3, start: "2026-12-03 09:00:00", service: "order-worker", scope: "io.opentelemetry.jdbc" }),
		]);

		const [row] = await held.rows("SELECT * FROM runs");
		expect(pick(row, ["trace_id", "span_id", "operation", "kind", "erp_kind", "started_by", "wait_us", "scheduled", "request_id", "items", "service_name"])).toEqual({
			trace_id: REMOTE,
			span_id: "b7ad6b7169203331",
			operation: "orders process",
			kind: 5,
			erp_kind: null,
			started_by: null,
			wait_us: null,
			scheduled: null,
			request_id: null,
			items: 1,
			service_name: "order-worker",
		});
		expect(await held.rows("SELECT span_id, operation, item FROM items")).toEqual([{ span_id: "c8be7c827a314442", operation: "orders process", item: "orders insert" }]);
		expect(await held.rows("SELECT span_id FROM range_spans ORDER BY span_id")).toEqual([{ span_id: "b7ad6b7169203331" }, { span_id: "c8be7c827a314442" }]);
	});

	it("gives a trace with two SERVER spans called from another system one row, the other spans its child spans", async () => {
		const held = await duckWith([
			span({ trace: REMOTE, id: "a1a1a1a1a1a1a1a1", parent: "00f067aa0ba902b7", name: "POST /orders", kind: 2, start: "2026-12-03 09:00:00", service: "orders" }),
			span({ trace: REMOTE, id: "a2a2a2a2a2a2a2a2", parent: "a1a1a1a1a1a1a1a1", name: "orders insert", kind: 3, start: "2026-12-03 09:00:01", service: "orders" }),
			span({ trace: REMOTE, id: "b1b1b1b1b1b1b1b1", parent: "11f067aa0ba902b7", name: "GET /orders", kind: 2, start: "2026-12-03 09:00:02", service: "orders" }),
		]);

		expect(await held.rows("SELECT span_id, items FROM runs")).toEqual([{ span_id: "a1a1a1a1a1a1a1a1", items: 2 }]);
		expect(await held.rows("SELECT span_id, operation FROM items ORDER BY span_id")).toEqual([
			{ span_id: "a2a2a2a2a2a2a2a2", operation: "POST /orders" },
			{ span_id: "b1b1b1b1b1b1b1b1", operation: "POST /orders" },
		]);
		expect((await held.run(REMOTE)).run.span_id).toBe("a1a1a1a1a1a1a1a1");
	});

	it("gives a failed CONSUMER root its error type from its exception event, and no ERP kind, starter or Error Log", async () => {
		const held = await duckWith([]);
		await held.setLive([
			request(
				[
					{
						trace: FAILED,
						id: "d9cf8d938b425553",
						name: "orders process",
						kind: 5,
						start: "2026-12-03 09:00:00",
						status: 2,
						events: [{ at: "2026-12-03 09:00:00", name: "exception", attributes: [{ key: "exception.type", value: { stringValue: "KeyError" } }] }],
					},
				],
				{ service: "order-worker", scope: "io.opentelemetry.rabbitmq" }
			),
		]);

		const { run: row, spans } = await held.run(FAILED);
		expect(pick(row, ["kind", "erp_kind", "failed", "error_type", "started_by", "operation"])).toEqual({
			kind: 5,
			erp_kind: null,
			failed: true,
			error_type: "KeyError",
			started_by: null,
			operation: "orders process",
		});
		expect(errorLogId(row)).toBeNull();
		expect(spans[0].events).toEqual([{ time: Date.parse("2026-12-03T09:00:00Z"), name: "exception", attributes: { "exception.type": "KeyError" } }]);
	});

	it("keeps an array or a map attribute as JSON text", async () => {
		const held = await duckWith([]);
		const array = { arrayValue: { values: [{ stringValue: "paid" }, { intValue: "2" }] } };
		const map = { kvlistValue: { values: [{ key: "lines", value: { intValue: 2 } }, { key: "gift", value: { boolValue: false } }] } };
		await held.setLive([
			request(
				[{ trace: REMOTE, name: "orders process", kind: 5, start: "2026-12-03 09:00:00", attributes: [{ key: "app.tags", value: array }, { key: "app.order", value: map }] }],
				{ scope: "io.opentelemetry.rabbitmq" }
			),
		]);

		expect(await held.rows("SELECT attributes FROM range_spans")).toEqual([{ attributes: '{"app.tags":"[\\"paid\\",2]","app.order":"{\\"lines\\":2,\\"gift\\":false}"}' }]);
	});

	it("keeps the first value of a repeated attribute key and drops an attribute with no key", async () => {
		const held = await duckWith([]);
		await held.setLive([
			request(
				[
					{
						trace: REMOTE,
						name: "orders process",
						kind: 5,
						start: "2026-12-03 09:00:00",
						attributes: [
							{ key: "messaging.system", value: { stringValue: "rabbitmq" } },
							{ value: { stringValue: "no key" } },
							{ key: "messaging.system", value: { stringValue: "kafka" } },
							{ key: "app.retried", value: { boolValue: true } },
						],
					},
				],
				{ scope: "io.opentelemetry.rabbitmq" }
			),
		]);

		expect(await held.rows("SELECT attributes FROM range_spans")).toEqual([{ attributes: '{"messaging.system":"rabbitmq","app.retried":"true"}' }]);
	});
});

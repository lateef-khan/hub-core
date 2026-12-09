import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Perspective needs a real browser: a stand-in takes its place, and keeps what the page asks of it.
const explore = vi.hoisted(() => ({ show: null, redraw: null, openRun: null }));
vi.mock("./components/Explore.vue", async () => {
	const { defineComponent, h } = await import("vue");
	return {
		default: defineComponent({
			emits: ["open-run", "failure"],
			setup(_, { emit, expose }) {
				explore.openRun = (traceId) => emit("open-run", traceId);
				expose({ show: explore.show, redraw: explore.redraw, save: async () => ({ table: "memory.runs" }) });
				return () => h("div", { "data-explore": "" });
			},
		}),
	};
});

// main.js puts `mount` on `window.hub_erp.traces`, as the Desk page finds it.
import "./main.js";

const { mount } = window.hub_erp.traces;

// DuckDB stands in with no runs: these tests are about the calls, not the data.
function fakeDuck() {
	return {
		clear: async () => {},
		setLive: async () => {},
		addDayFiles: async () => [],
		freshRuns: async () => {},
		rows: async () => [],
		run: async () => ({ run: null, spans: [] }),
		close: () => {},
	};
}

const JOB = "acme_custom.mail.jobs.draft_replies";

function memoryStorage() {
	const values = new Map();
	return { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => values.set(key, String(value)), removeItem: (key) => values.delete(key) };
}

// The day-file calls answer with no bucket, and no live runs.
const noDays = async (method) => (method === "get_live_events" ? { requests: [], truncated: false } : { links: [], has_bucket: false, next_cursor: null });

beforeEach(() => {
	explore.show = vi.fn(async () => {});
	explore.redraw = vi.fn(async () => {});
});

let host;
afterEach(() => {
	host?.remove();
});

describe("the Traces page's app", () => {
	it("hands the page to the framework's own not-permitted screen, once, when the user's roles do not allow the calls", async () => {
		host = document.createElement("div");
		document.body.append(host);
		const refused = Object.assign(new Error("You may not open Traces."), { exc_type: "PermissionError" });
		const notPermitted = vi.fn();

		const app = mount(host, {
			call: async () => Promise.reject(refused),
			notPermitted,
			startDuck: async () => fakeDuck(),
			site: "erp.example.com",
			storage: memoryStorage(),
			now: () => Date.parse("2026-12-03T14:30:00Z"),
		});
		app.show([]);
		await flushPromises();

		expect(notPermitted).toHaveBeenCalledTimes(1);
		app.destroy();
	});

	it("draws the page again each time the person comes back to it", async () => {
		host = document.createElement("div");
		document.body.append(host);
		const errors = vi.spyOn(console, "error").mockImplementation(() => {});

		const app = mount(host, {
			call: noDays,
			notPermitted: vi.fn(),
			startDuck: async () => fakeDuck(),
			site: "erp.example.com",
			storage: memoryStorage(),
			now: () => Date.parse("2026-12-03T14:30:00Z"),
		});
		for (let visit = 1; visit <= 3; visit += 1) {
			app.show([]);
			await flushPromises();
			expect(host.querySelector("[data-explore]"), `visit ${visit}`).not.toBeNull();
		}

		expect(errors).not.toHaveBeenCalled();
		errors.mockRestore();
		app.destroy();
	});

	it("says a bucket that cannot be read in place, with the server's reason", async () => {
		host = document.createElement("div");
		document.body.append(host);
		const failed = Object.assign(new Error("The bucket could not be read. Try again, or ask an administrator."), { exc_type: "ValidationError" });

		const app = mount(host, {
			call: async (method) => (method === "get_live_events" ? { requests: [], truncated: false } : Promise.reject(failed)),
			notPermitted: vi.fn(),
			startDuck: async () => fakeDuck(),
			site: "erp.example.com",
			storage: memoryStorage(),
			now: () => Date.parse("2026-12-03T14:30:00Z"),
		});
		app.show([]);
		await flushPromises();

		expect(host.textContent).toContain("The bucket could not be read. Try again, or ask an administrator.");
		app.destroy();
	});

	it("opens the view left open, by its name", async () => {
		host = document.createElement("div");
		document.body.append(host);
		const storage = memoryStorage();
		const failedJobs = { id: "v1", name: "Failed jobs", config: { table: "memory.runs", plugin: "Datagrid", filter: [["failed", "==", true]] }, updated: 1 };
		storage.setItem("hub_erp.traces.views.erp.example.com.jane@example.com", JSON.stringify({ version: 2, views: [failedJobs] }));
		storage.setItem("hub_erp.traces.view.erp.example.com.jane@example.com", "v1");

		const app = mount(host, {
			call: noDays,
			notPermitted: vi.fn(),
			startDuck: async () => fakeDuck(),
			site: "erp.example.com",
			user: "jane@example.com",
			storage,
			now: () => Date.parse("2026-12-03T14:30:00Z"),
		});
		app.show([]);
		await flushPromises();

		expect(host.querySelector("[data-open-view]").textContent).toContain("Failed jobs");
		expect(explore.show).toHaveBeenCalledTimes(1);
		expect(explore.show).toHaveBeenCalledWith(failedJobs);
		app.destroy();
	});

	it("opens a trace in the drawer when its row in Perspective is clicked", async () => {
		host = document.createElement("div");
		document.body.append(host);
		const run = { trace_id: "t1", span_id: "s1", kind: 5, erp_kind: "job", operation: JOB, name: JOB, started: Date.parse("2026-12-03T09:00:00Z"), ended: Date.parse("2026-12-03T09:00:02Z"), failed: false, started_by: "scheduler", items: 0 };
		const duck = { ...fakeDuck(), run: vi.fn(async () => ({ run, spans: [] })) };

		const app = mount(host, {
			call: noDays,
			notPermitted: vi.fn(),
			startDuck: async () => duck,
			site: "erp.example.com",
			storage: memoryStorage(),
			now: () => Date.parse("2026-12-03T14:30:00Z"),
		});
		app.show([]);
		await flushPromises();
		explore.openRun("t1");
		await flushPromises();

		expect(duck.run).toHaveBeenCalledWith("t1");
		expect(host.querySelector("[data-run-drawer]").textContent).toContain(JOB);
		app.destroy();
	});
});

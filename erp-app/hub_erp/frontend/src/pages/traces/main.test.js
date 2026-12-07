import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

// main.js puts `mount` on `window.hub_erp.traces`, as the Desk page finds it.
import "./main.js";

const { mount } = window.hub_erp.traces;

// DuckDB stands in with no runs: these tests are about the calls, not the data.
function fakeDuck() {
	const none = { runs: 0, failed: 0, operations: 0, failing_operations: 0, duration_p95: null, duration_max: null, wait_p95: null, wait_max: null };
	return {
		clear: async () => {},
		setLive: async () => {},
		addDayFiles: async () => [],
		options: async () => ({ operations: [], errorTypes: [], services: [], itemOperations: [] }),
		totals: async () => none,
		perPeriod: async () => [],
		runs: async () => [],
		run: async () => [],
		itemFields: async () => ({ kinds: [], fields: [] }),
		itemsPerPeriod: async () => ({ rows: [], values: 0, top: [] }),
		close: () => {},
	};
}

const JOB = "acme_custom.mail.jobs.draft_replies";
const REPLY = "acme_custom.mail.draft_reply";

// A mail job whose reply items say what became of each email.
function mailDuck() {
	return {
		...fakeDuck(),
		options: async () => ({ operations: [JOB], errorTypes: [], services: [], itemOperations: [JOB] }),
		itemFields: async () => ({
			kinds: [{ item: REPLY, items: 5 }],
			fields: [{ item: REPLY, field: "acme.mail.outcome", items: 5, values: 2, samples: ["drafted", "skipped"] }],
		}),
		itemsPerPeriod: async () => ({
			rows: [
				{ period: "2026-12-03", bucket: "drafted", n: 4 },
				{ period: "2026-12-03", bucket: "skipped", n: 1 },
			],
			values: 2,
			top: ["drafted", "skipped"],
		}),
		runs: vi.fn(async () => []),
	};
}

function memoryStorage() {
	const values = new Map();
	return { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => values.set(key, String(value)) };
}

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
			call: async (method) => (method === "get_live_events" ? { requests: [], truncated: false } : { links: [], has_bucket: false, next_cursor: null }),
			notPermitted: vi.fn(),
			startDuck: async () => fakeDuck(),
			site: "erp.example.com",
			storage: memoryStorage(),
			now: () => Date.parse("2026-12-03T14:30:00Z"),
		});
		for (let visit = 1; visit <= 3; visit += 1) {
			app.show([]);
			await flushPromises();
			expect(host.querySelector("[data-totals]"), `visit ${visit}`).not.toBeNull();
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

	it("opens the view left open on its operation and labels, and a click on a value keeps the runs with such an item", async () => {
		host = document.createElement("div");
		document.body.append(host);
		const storage = memoryStorage();
		storage.setItem(
			"hub_erp.traces.views.erp.example.com.jane@example.com",
			JSON.stringify({
				version: 1,
				views: [{ id: "v1", name: "AI Drafts", operation: JOB, item: REPLY, field: "acme.mail.outcome", values: [{ value: "drafted", label: "AI Draft", color: null }] }],
			})
		);
		storage.setItem("hub_erp.traces.view.erp.example.com.jane@example.com", "v1");
		const duck = mailDuck();

		const app = mount(host, {
			call: async (method) => (method === "get_live_events" ? { requests: [], truncated: false } : { links: [], has_bucket: false, next_cursor: null }),
			notPermitted: vi.fn(),
			startDuck: async () => duck,
			site: "erp.example.com",
			user: "jane@example.com",
			storage,
			now: () => Date.parse("2026-12-03T14:30:00Z"),
		});
		app.show([]);
		await flushPromises();

		expect(host.querySelector("[data-open-view]").textContent).toContain("AI Drafts");
		expect(host.querySelector('[data-legend] [data-value="drafted"]').textContent).toContain("AI Draft");

		host.querySelector('[data-legend] [data-value="drafted"]').click();
		await flushPromises();

		expect(duck.runs).toHaveBeenLastCalledWith(
			expect.objectContaining({ operations: [JOB], itemMatch: expect.objectContaining({ operation: JOB, item: REPLY, field: "acme.mail.outcome", bucket: "drafted" }) }),
			expect.anything()
		);
		app.destroy();
	});
});

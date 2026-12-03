import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

// main.js puts `mount` on `window.hub_erp.job_events`, as the Desk page finds it.
import "./main.js";

const { mount } = window.hub_erp.job_events;

// DuckDB stands in with no runs: these tests are about the calls, not the data.
function fakeDuck() {
	const none = { runs: 0, failed: 0, jobs: 0, failing_jobs: 0, duration_p95: null, duration_max: null, wait_p95: null, wait_max: null };
	return {
		clear: async () => {},
		setLive: async () => {},
		addDayFile: async () => {},
		options: async () => ({ jobs: [], errorTypes: [], services: [] }),
		totals: async () => none,
		perPeriod: async () => [],
		runs: async () => [],
		run: async () => [],
		close: () => {},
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

describe("the Job Events page's app", () => {
	it("hands the page to the framework's own not-permitted screen, once, when the user's roles do not allow the calls", async () => {
		host = document.createElement("div");
		document.body.append(host);
		const refused = Object.assign(new Error("You may not open Job Events."), { exc_type: "PermissionError" });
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
});

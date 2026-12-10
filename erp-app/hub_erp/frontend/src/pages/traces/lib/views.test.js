import { describe, expect, it } from "vitest";

import { RUNS } from "./columns.js";
import { browserViews } from "./views.js";

function memoryStorage() {
	const values = new Map();
	return {
		getItem: (key) => values.get(key) ?? null,
		setItem: (key, value) => values.set(key, String(value)),
		removeItem: (key) => values.delete(key),
	};
}

const FAILED = {
	name: "Failed by operation",
	config: {
		version: "5.12.0",
		plugin: "Datagrid",
		table: "memory.runs",
		group_by: ["operation"],
		split_by: [],
		columns: ["trace_id"],
		filter: [["failed", "==", true]],
		sort: [],
		expressions: {},
		aggregates: { trace_id: "count" },
		settings: false,
		theme: "Hub",
		title: null,
		plugin_config: {},
		columns_config: {},
		group_rollup_mode: "rollup",
		split_rollup_mode: "flat",
	},
};

describe("the views kept in this browser", () => {
	it("gives back a saved view with Perspective's config, and lists it", async () => {
		const views = browserViews(memoryStorage(), "erp.example.com", "jane@example.com");

		const saved = await views.save(FAILED);

		expect(await views.load(saved.id)).toMatchObject(FAILED);
		expect((await views.list()).map((view) => view.name)).toEqual(["Failed by operation"]);
	});

	it("replaces a view saved again under its id, and forgets a removed one", async () => {
		const views = browserViews(memoryStorage(), "erp.example.com", "jane@example.com");
		const saved = await views.save(FAILED);

		await views.save({ ...saved, name: "Failures" });
		expect((await views.list()).map((view) => view.name)).toEqual(["Failures"]);

		await views.remove(saved.id);
		expect(await views.list()).toEqual([]);
		expect(await views.load(saved.id)).toBeNull();
	});

	it("keeps each user's and each site's views apart in one browser", async () => {
		const storage = memoryStorage();
		await browserViews(storage, "erp.example.com", "jane@example.com").save(FAILED);

		expect(await browserViews(storage, "erp.example.com", "sam@example.com").list()).toEqual([]);
		expect(await browserViews(storage, "test.example.com", "jane@example.com").list()).toEqual([]);
	});

	it("drops a kept entry that is not a view, and reads nothing from storage that is not JSON", async () => {
		const storage = memoryStorage();
		const key = "hub_erp.traces.views.erp.example.com.jane@example.com";
		storage.setItem(key, JSON.stringify({ version: 2, views: [{ id: "a", name: "No config" }, { ...FAILED, id: "b" }] }));

		expect((await browserViews(storage, "erp.example.com", "jane@example.com").list()).map((view) => view.id)).toEqual(["b"]);

		storage.setItem(key, "{not json");
		expect(await browserViews(storage, "erp.example.com", "jane@example.com").list()).toEqual([]);
	});

	it("says so when the browser will not keep a view", async () => {
		const full = {
			...memoryStorage(),
			setItem: () => {
				throw new DOMException("The quota has been exceeded.", "QuotaExceededError");
			},
		};

		await expect(browserViews(full, "erp.example.com", "jane@example.com").save(FAILED)).rejects.toThrow("This browser would not keep the view");
	});

	it("remembers the view left open, until it is closed", async () => {
		const views = browserViews(memoryStorage(), "erp.example.com", "jane@example.com");
		const saved = await views.save(FAILED);

		await views.rememberOpen(saved.id);
		expect(await views.lastOpen()).toBe(saved.id);

		await views.rememberOpen(null);
		expect(await views.lastOpen()).toBeNull();
	});

	it("opens a view saved in English after the language changes to German", async () => {
		const storage = memoryStorage();
		const english = {
			name: "Slow failures",
			config: {
				plugin: "Datagrid",
				table: RUNS,
				group_by: ["Operation"],
				split_by: ["Kind"],
				columns: ["Duration (s)", "Slow", null],
				filter: [["Failed", "==", true]],
				sort: [["Start time", "desc"]],
				expressions: { Slow: `CASE WHEN "Duration (s)" > 2 AND "Error type" <> 'Operation' THEN 1 ELSE 0 END` },
				aggregates: { "Duration (s)": "p95", Slow: "sum" },
				columns_config: { "Duration (s)": { fixed: 1 } },
			},
		};
		const saved = await browserViews(storage, "erp.example.com", "jane@example.com").save(english);
		const german = {
			Operation: "Vorgang",
			Kind: "Art",
			"Duration (s)": "Dauer (s)",
			Failed: "Fehlgeschlagen",
			"Start time": "Beginn",
			"Error type": "Fehlerart",
		};
		globalThis.__ = (text) => german[text] ?? text;
		try {
			expect((await browserViews(storage, "erp.example.com", "jane@example.com").load(saved.id)).config).toEqual({
				plugin: "Datagrid",
				table: RUNS,
				group_by: ["Vorgang"],
				split_by: ["Art"],
				columns: ["Dauer (s)", "Slow", null],
				filter: [["Fehlgeschlagen", "==", true]],
				sort: [["Beginn", "desc"]],
				expressions: { Slow: `CASE WHEN "Dauer (s)" > 2 AND "Fehlerart" <> 'Operation' THEN 1 ELSE 0 END` },
				aggregates: { "Dauer (s)": "p95", Slow: "sum" },
				columns_config: { "Dauer (s)": { fixed: 1 } },
			});
		} finally {
			delete globalThis.__;
		}
	});

	it("keeps a filter on a value in words when the language changes, and back", async () => {
		const storage = memoryStorage();
		const english = {
			name: "Scheduled server spans",
			config: {
				plugin: "Datagrid",
				table: RUNS,
				columns: ["Operation"],
				filter: [
					["Kind", "==", "Server"],
					["ERP kind", "==", "Job run"],
					["Started by", "in", ["Scheduler", "OAuth"]],
				],
			},
		};
		const saved = await browserViews(storage, "erp.example.com", "jane@example.com").save(english);
		const german = {
			Operation: "Vorgang",
			Kind: "Art",
			Server: "Serverseitig",
			"ERP kind": "ERP-Art",
			"Job run": "Joblauf",
			"Started by": "Gestartet von",
			Scheduler: "Planer",
		};
		globalThis.__ = (text) => german[text] ?? text;
		try {
			const views = browserViews(storage, "erp.example.com", "jane@example.com");
			const inGerman = await views.load(saved.id);
			expect(inGerman.config.filter).toEqual([
				["Art", "==", "Serverseitig"],
				["ERP-Art", "==", "Joblauf"],
				["Gestartet von", "in", ["Planer", "OAuth"]],
			]);
			await views.save(inGerman);
		} finally {
			delete globalThis.__;
		}

		expect((await browserViews(storage, "erp.example.com", "jane@example.com").load(saved.id)).config.filter).toEqual(english.config.filter);
	});

	it("opens a view kept before filter values were kept by key, as it was saved", async () => {
		const storage = memoryStorage();
		const old = { id: "old", name: "Server spans", updated: 1, config: { table: RUNS, filter: [["kind", "==", "Server"]] } };
		storage.setItem("hub_erp.traces.views.erp.example.com.jane@example.com", JSON.stringify({ version: 2, views: [old] }));

		expect((await browserViews(storage, "erp.example.com", "jane@example.com").load("old")).config.filter).toEqual([["Kind", "==", "Server"]]);
	});
});

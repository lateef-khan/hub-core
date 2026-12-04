import { describe, expect, it } from "vitest";

import { browserViews } from "./views.js";

function memoryStorage() {
	const values = new Map();
	return {
		getItem: (key) => values.get(key) ?? null,
		setItem: (key, value) => values.set(key, String(value)),
		removeItem: (key) => values.delete(key),
	};
}

const DRAFTS = {
	name: "AI Drafts",
	operation: "acme_custom.mail.jobs.draft_replies",
	item: "acme_custom.mail.draft_reply",
	field: "acme.mail.outcome",
	values: [
		{ value: "drafted", label: "AI Draft", color: null },
		{ value: "skipped", label: "AI Skipped", color: "#c98c28" },
	],
};

describe("the views kept in this browser", () => {
	it("gives back a saved view with its operation, item, field and labels, and lists it", async () => {
		const views = browserViews(memoryStorage(), "erp.example.com", "jane@example.com");

		const saved = await views.save(DRAFTS);

		expect(await views.load(saved.id)).toMatchObject(DRAFTS);
		expect((await views.list()).map((view) => view.name)).toEqual(["AI Drafts"]);
	});

	it("replaces a view saved again under its id, and forgets a removed one", async () => {
		const views = browserViews(memoryStorage(), "erp.example.com", "jane@example.com");
		const saved = await views.save(DRAFTS);

		await views.save({ ...saved, name: "Drafts" });
		expect((await views.list()).map((view) => view.name)).toEqual(["Drafts"]);

		await views.remove(saved.id);
		expect(await views.list()).toEqual([]);
		expect(await views.load(saved.id)).toBeNull();
	});

	it("keeps each user's and each site's views apart in one browser", async () => {
		const storage = memoryStorage();
		await browserViews(storage, "erp.example.com", "jane@example.com").save(DRAFTS);

		expect(await browserViews(storage, "erp.example.com", "sam@example.com").list()).toEqual([]);
		expect(await browserViews(storage, "test.example.com", "jane@example.com").list()).toEqual([]);
	});

	it("drops a kept entry that is not a view, and reads nothing from storage that is not JSON", async () => {
		const storage = memoryStorage();
		const key = "hub_erp.job_events.views.erp.example.com.jane@example.com";
		storage.setItem(key, JSON.stringify({ version: 1, views: [{ id: "a", name: "No field", operation: "x" }, { ...DRAFTS, id: "b" }] }));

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

		await expect(browserViews(full, "erp.example.com", "jane@example.com").save(DRAFTS)).rejects.toThrow("This browser would not keep the view");
	});

	it("remembers the view left open, until it is closed", async () => {
		const views = browserViews(memoryStorage(), "erp.example.com", "jane@example.com");
		const saved = await views.save(DRAFTS);

		await views.rememberOpen(saved.id);
		expect(await views.lastOpen()).toBe(saved.id);

		await views.rememberOpen(null);
		expect(await views.lastOpen()).toBeNull();
	});
});

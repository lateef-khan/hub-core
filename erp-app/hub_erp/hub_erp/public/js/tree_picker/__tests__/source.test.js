// License: MIT
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clear } from "../../data/index.js";
import { METHOD, createSearcher, createSource } from "../source.js";

const STORE = Symbol.for("hub_erp.data.store");
const FIELD = { doctype: "Warehouse", filters: { company: "Test Company" }, reference_doctype: "Stock Entry" };

// The server, through the shared data module's own call (a silent call goes through `fetch`): the bodies it got.
function fakeServer(answer = { rows: [], next: null }) {
	const asked = [];
	globalThis.fetch = vi.fn(async (url, options) => {
		asked.push({ url, body: JSON.parse(options.body) });
		return { ok: true, json: async () => ({ message: typeof answer === "function" ? answer() : answer }) };
	});
	return asked;
}

beforeEach(() => {
	delete globalThis[STORE];
});

afterEach(() => {
	delete globalThis.fetch;
	vi.useRealTimers();
});

describe("createSource", () => {
	it("asks the tree picker's method for one page of a group, with the field's filters", async () => {
		const asked = fakeServer({ rows: [{ name: "Bin 1" }], next: 40 });

		const answer = await createSource(FIELD).page("Stores", 0);

		expect(answer).toEqual({ rows: [{ name: "Bin 1" }], next: 40 });
		expect(asked).toEqual([
			{ url: `/api/method/${METHOD}`, body: { ...FIELD, parent: "Stores", start: 0 } },
		]);
	});

	it("keeps a page in the shared store: a second open of the same group, from any field with the same filters, asks once", async () => {
		const asked = fakeServer();

		await createSource(FIELD).page("", 0);
		await createSource({ ...FIELD }).page("", 0);

		expect(asked).toHaveLength(1);
	});

	it("asks again once a change to the tree's DocType clears the store (a save, or Create a new ...)", async () => {
		const asked = fakeServer();
		const source = createSource(FIELD);

		await source.page("", 0);
		await clear("Warehouse");
		await source.page("", 0);

		expect(asked).toHaveLength(2);
	});

	it("does not mix up two trees: a change to Item Group leaves the Warehouse pages kept", async () => {
		const asked = fakeServer();
		const source = createSource(FIELD);

		await source.page("", 0);
		await clear("Item Group");
		await source.page("", 0);

		expect(asked).toHaveLength(1);
	});

	it("sends a search's text and gives its rows", async () => {
		const asked = fakeServer({ rows: [{ name: "Bin 1", match: true }] });

		const rows = await createSource(FIELD).search("dock");

		expect(rows).toEqual([{ name: "Bin 1", match: true }]);
		expect(asked[0].body).toEqual({ ...FIELD, txt: "dock" });
	});

	it("stops a search on its way: its call is cancelled", async () => {
		let signal = null;
		globalThis.fetch = vi.fn((url, options) => {
			signal = options.signal;
			return new Promise(() => {});
		});
		const source = createSource(FIELD);

		const pending = source.search("dock");
		await vi.waitFor(() => expect(signal).not.toBeNull());
		source.stopSearch("dock");

		await expect(pending).rejects.toThrow();
		expect(signal.aborted).toBe(true);
	});
});

describe("createSearcher", () => {
	beforeEach(() => vi.useFakeTimers());

	it("asks once, 150 ms after the last letter typed", async () => {
		const run = vi.fn(async () => ["Bin 1"]);
		const onResult = vi.fn();
		const searcher = createSearcher({ run, cancel: vi.fn(), onResult });

		searcher.search("b");
		await vi.advanceTimersByTimeAsync(100);
		searcher.search("bi");
		await vi.advanceTimersByTimeAsync(100);
		searcher.search("bin");
		await vi.advanceTimersByTimeAsync(149);

		expect(run).not.toHaveBeenCalled();

		await vi.advanceTimersByTimeAsync(1);

		expect(run).toHaveBeenCalledTimes(1);
		expect(run.mock.calls[0][0]).toBe("bin");
		expect(onResult).toHaveBeenCalledWith("bin", ["Bin 1"]);
	});

	it("cancels a search still on its way when a newer one starts, and never shows its answer", async () => {
		const answers = [];
		const run = vi.fn((text) => new Promise((resolve) => answers.push({ text, resolve })));
		const cancel = vi.fn();
		const onResult = vi.fn();
		const searcher = createSearcher({ run, cancel, onResult });

		searcher.search("bin");
		await vi.advanceTimersByTimeAsync(150);
		searcher.search("bin 2");
		await vi.advanceTimersByTimeAsync(150);
		answers[1].resolve(["Bin 2"]);
		answers[0].resolve(["Bin 1", "Bin 2"]);
		await vi.advanceTimersByTimeAsync(0);

		expect(cancel).toHaveBeenCalledWith("bin");
		expect(onResult.mock.calls).toEqual([["bin 2", ["Bin 2"]]]);
	});

	it("shows nothing once the search is stopped (the person picked or closed the list)", async () => {
		const run = vi.fn(async () => ["Bin 1"]);
		const onResult = vi.fn();
		const searcher = createSearcher({ run, cancel: vi.fn(), onResult });

		searcher.search("bin");
		searcher.stop();
		await vi.advanceTimersByTimeAsync(500);

		expect(run).not.toHaveBeenCalled();
		expect(onResult).not.toHaveBeenCalled();
	});
});

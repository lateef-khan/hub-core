import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createSearcher, createSource } from "../source.js";

describe("createSearcher", () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => vi.useRealTimers());

	it("asks once, 150 ms after the last letter typed", async () => {
		const run = vi.fn(async () => ["Bin 1"]);
		const onResult = vi.fn();
		const searcher = createSearcher({ run, onResult });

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
		const run = vi.fn((text, signal) => new Promise((resolve) => answers.push({ text, signal, resolve })));
		const onResult = vi.fn();
		const searcher = createSearcher({ run, onResult });

		searcher.search("bin");
		await vi.advanceTimersByTimeAsync(150);
		searcher.search("bin 2");
		await vi.advanceTimersByTimeAsync(150);
		answers[1].resolve(["Bin 2"]);
		answers[0].resolve(["Bin 1", "Bin 2"]);
		await vi.advanceTimersByTimeAsync(0);

		expect(answers[0].signal.aborted).toBe(true);
		expect(onResult.mock.calls).toEqual([["bin 2", ["Bin 2"]]]);
	});

	it("shows nothing once the search is stopped (the person picked or closed the list)", async () => {
		const run = vi.fn(async () => ["Bin 1"]);
		const onResult = vi.fn();
		const searcher = createSearcher({ run, onResult });

		searcher.search("bin");
		searcher.stop();
		await vi.advanceTimersByTimeAsync(500);

		expect(run).not.toHaveBeenCalled();
		expect(onResult).not.toHaveBeenCalled();
	});
});

describe("createSource", () => {
	const WHOLE = { rows: [{ name: "Stores", parent: null, has_children: false, pickable: true }], complete: true };

	it("reads a whole small tree once for fields with the same list and filters", async () => {
		const call = vi.fn(async () => WHOLE);
		const args = { doctype: "Warehouse", filters: { company: "Test Company" }, reference_doctype: "Issue" };

		await createSource(call, args).start();
		const second = await createSource(call, { ...args }).start();

		expect(second).toEqual(WHOLE);
		expect(call).toHaveBeenCalledTimes(1);
	});

	it("reads again for other filters", async () => {
		const call = vi.fn(async () => WHOLE);

		await createSource(call, { doctype: "Item Group", filters: { is_group: 0 } }).start();
		await createSource(call, { doctype: "Item Group", filters: { is_group: 1 } }).start();

		expect(call).toHaveBeenCalledTimes(2);
	});

	it("does not keep the top level of a big tree, which is only the first page", async () => {
		const call = vi.fn(async () => ({ rows: [], complete: false, more: true }));

		await createSource(call, { doctype: "Territory" }).start();
		await createSource(call, { doctype: "Territory" }).start();

		expect(call).toHaveBeenCalledTimes(2);
	});
});

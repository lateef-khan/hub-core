import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createSearch, PAUSE_MS } from "./search.js";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("createSearch", () => {
	it("asks once, after the pause, for the text the user stopped on", async () => {
		const find = vi.fn().mockResolvedValue([{ customer: "Jane Alvarez" }]);
		const done = vi.fn();
		const search = createSearch(find);
		search.ask("ja", done);
		search.ask("jane", done);
		await vi.advanceTimersByTimeAsync(PAUSE_MS);
		expect(find).toHaveBeenCalledOnce();
		expect(find).toHaveBeenCalledWith("jane");
		expect(done).toHaveBeenCalledWith([{ customer: "Jane Alvarez" }]);
	});

	it("answers a text that is too short with no rows and asks nothing", () => {
		const find = vi.fn();
		const done = vi.fn();
		createSearch(find).ask(" j ", done);
		expect(done).toHaveBeenCalledWith([]);
		expect(find).not.toHaveBeenCalled();
	});

	it("drops the answer of a search the user has typed past", async () => {
		let answerFirst;
		const find = vi
			.fn()
			.mockReturnValueOnce(new Promise((resolve) => (answerFirst = resolve)))
			.mockResolvedValueOnce([{ customer: "second" }]);
		const done = vi.fn();
		const search = createSearch(find);
		search.ask("first", done);
		await vi.advanceTimersByTimeAsync(PAUSE_MS);
		search.ask("second", done);
		await vi.advanceTimersByTimeAsync(PAUSE_MS);
		answerFirst([{ customer: "first" }]);
		await vi.advanceTimersByTimeAsync(0);
		expect(done.mock.calls).toEqual([[[{ customer: "second" }]]]);
	});

	it("drops a search that is cancelled, and shows no rows when the server fails", async () => {
		const done = vi.fn();
		const search = createSearch(vi.fn().mockResolvedValue([{ customer: "x" }]));
		search.ask("jane", done);
		search.cancel();
		await vi.advanceTimersByTimeAsync(PAUSE_MS);
		expect(done).not.toHaveBeenCalled();
		createSearch(() => Promise.reject(new Error("down"))).ask("jane", done);
		await vi.advanceTimersByTimeAsync(PAUSE_MS);
		expect(done).toHaveBeenCalledWith([]);
	});
});
